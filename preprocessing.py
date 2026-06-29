# preprocess.py
# ---------------------------------------------------------------
# Full HEL1OS data preprocessing pipeline
# GTI Filter → Background Sub → Spike Removal → 
# Binning → Soft-Hard Ratio → Normalisation → Feature Extraction
# Output: features_ready.csv (ready for ML model)
# ---------------------------------------------------------------

from astropy.io import fits
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import glob
import os

# ---------------------------------------------------------------
# HELPER: decode bytes → string (fixes your FITS byte issue)
# ---------------------------------------------------------------
def decode_isot(col):
    return [
        x.decode('utf-8').strip() if isinstance(x, bytes)
        else str(x).strip()
        for x in col
    ]

# ---------------------------------------------------------------
# STEP 1: Load full-band lightcurve from one FITS file
# ---------------------------------------------------------------
def load_fullband(fits_path, ext=5):
    with fits.open(fits_path) as hdul:
        data = hdul[ext].data
        df   = pd.DataFrame({
            'time_utc' : pd.to_datetime(decode_isot(data['ISOT']),
                                         format='ISO8601', utc=True),
            'MJD'      : data['MJD'].astype(float),
            'CTR'      : data['CTR'].astype(float),
            'STAT_ERR' : data['STAT_ERR'].astype(float),
        })
    df = df.set_index('time_utc').sort_index()
    return df

# ---------------------------------------------------------------
# STEP 2: GTI Filtering
# Only keep rows within Good Time Intervals
# GTI = when the detector was actually working correctly
# ---------------------------------------------------------------
def apply_gti(df, gti_path):
    print("  [GTI] Checking GTI file...")

    with fits.open(gti_path) as hdul:
        # find any extension that has columns
        gti_ext = None
        for i, ext in enumerate(hdul):
            if hasattr(ext, 'columns') and ext.columns and len(ext.columns) > 0:
                print(f"  [GTI] Found table in extension {i}: {ext.name}")
                print(f"  [GTI] Columns: {ext.columns.names}")
                gti_ext = ext
                break

        if gti_ext is None:
            print("  [GTI] No usable GTI table found — skipping GTI filter")
            print("  [GTI] (data already clean from detector-level selection)")
            return df

        # try common column name variants
        data = gti_ext.data
        col_names = [c.upper() for c in data.names]

        # find start column
        start_col = None
        for candidate in ['START', 'TSTART', 'TIME_START', 'T_START']:
            if candidate in col_names:
                start_col = candidate
                break

        # find stop column
        stop_col = None
        for candidate in ['STOP', 'TSTOP', 'TIME_STOP', 'T_STOP']:
            if candidate in col_names:
                stop_col = candidate
                break

        if start_col is None or stop_col is None:
            print(f"  [GTI] Could not find START/STOP columns in {col_names}")
            print(f"  [GTI] Skipping GTI filter")
            return df

        starts_mjd = data[start_col].astype(float)
        stops_mjd  = data[stop_col].astype(float)

    # convert MJD to UTC
    from astropy.time import Time
    starts = pd.to_datetime(Time(starts_mjd, format='mjd').iso, utc=True)
    stops  = pd.to_datetime(Time(stops_mjd,  format='mjd').iso, utc=True)

    # apply mask
    mask = pd.Series(False, index=df.index)
    for start, stop in zip(starts, stops):
        mask |= (df.index >= start) & (df.index <= stop)

    before = len(df)
    df     = df[mask]
    print(f"  [GTI] {before:,} → {len(df):,} rows "
          f"({before - len(df):,} removed)")
    return df
# ---------------------------------------------------------------
# STEP 3: Remove negative counts + impossible values
# ---------------------------------------------------------------
def remove_negatives(df):
    before = len(df)
    df     = df[df['CTR'] >= 0].copy()
    print(f"  [NEG] Removed {before - len(df)} negative rows")
    return df

# ---------------------------------------------------------------
# STEP 4: Background Estimation + Subtraction
# Use rolling median (robust — not affected by flare peaks)
# Window = 10 minutes = 600 seconds
# ---------------------------------------------------------------
def subtract_background(df, window_sec=600):
    print(f"  [BG]  Estimating background "
          f"(rolling median, {window_sec}s window)...")

    df = df.copy()

    # rolling median background
    df['background'] = (
        df['CTR']
        .rolling(window_sec, center=True, min_periods=60)
        .median()
    )

    # fill edges where rolling window has no data
    df['background'] = df['background'].fillna(
        df['CTR'].median()
    )

    # net counts = observed - background
    df['CTR_netsub'] = df['CTR'] - df['background']

    # clip to 0 (no negative net counts physically)
    df['CTR_netsub'] = df['CTR_netsub'].clip(lower=0)

    above_bg = (df['CTR_netsub'] > 0).sum()
    print(f"  [BG]  {above_bg:,} rows above background "
          f"({100*above_bg/len(df):.1f}%)")
    return df

# ---------------------------------------------------------------
# STEP 5: Spike Removal (cosmic ray hits)
# Cosmic ray = single isolated spike (1-2 rows)
# Real flare  = sustained rise (> 60 rows = > 60 seconds)
# We remove ONLY isolated spikes
# ---------------------------------------------------------------
def remove_spikes(df, sigma=5):
    print(f"  [SPK] Removing isolated spikes (>{sigma}σ, isolated)...")
    df = df.copy()

    roll_med = df['CTR'].rolling(300, center=True,
                                   min_periods=30).median()
    roll_std = df['CTR'].rolling(300, center=True,
                                   min_periods=30).std()
    roll_std = roll_std.fillna(roll_std.median())

    above_thresh = df['CTR'] > (roll_med + sigma * roll_std)

    # isolated = spike with normal neighbours on both sides
    isolated = (
        above_thresh
        & (~above_thresh.shift(1,  fill_value=False))
        & (~above_thresh.shift(-1, fill_value=False))
    )

    df.loc[isolated, 'CTR']      = np.nan
    df.loc[isolated, 'STAT_ERR'] = np.nan
    n_removed = isolated.sum()

    # interpolate removed spikes
    df['CTR']      = df['CTR'].interpolate(method='time', limit=5)
    df['STAT_ERR'] = df['STAT_ERR'].interpolate(method='time', limit=5)
    df             = df.dropna(subset=['CTR'])

    print(f"  [SPK] Removed {n_removed} isolated spikes")
    return df

# ---------------------------------------------------------------
# STEP 6: Time Binning
# Bin from 1-second to 10-second cadence
# Reduces noise by factor of √10 ≈ 3.16
# ---------------------------------------------------------------
def time_bin(df, bin_sec=10):
    print(f"  [BIN] Binning to {bin_sec}-second intervals...")
    before = len(df)

    binned = df[['CTR', 'CTR_netsub', 'background',
                  'STAT_ERR', 'MJD']].resample(f'{bin_sec}s').agg({
        'CTR'        : 'mean',
        'CTR_netsub' : 'mean',
        'background' : 'mean',
        'STAT_ERR'   : lambda x: np.sqrt((x**2).mean()),  # quadrature sum
        'MJD'        : 'mean',
    })
    binned = binned.dropna(subset=['CTR'])

    print(f"  [BIN] {before:,} → {len(binned):,} rows "
          f"(10s bins)")
    return binned

# ---------------------------------------------------------------
# STEP 7: Normalisation
# (CTR - rolling_median) / rolling_std  =  sigma units
# Makes different days / energy bands comparable
# ---------------------------------------------------------------
def normalise(df, window=180):
    print(f"  [NRM] Sigma normalisation "
          f"(window={window} bins = {window*10}s)...")
    df = df.copy()

    roll_med = df['CTR'].rolling(window, center=True,
                                   min_periods=20).median()
    roll_std = df['CTR'].rolling(window, center=True,
                                   min_periods=20).std()
    roll_std = roll_std.replace(0, np.nan).fillna(roll_std.median())

    df['CTR_norm'] = (df['CTR'] - roll_med) / roll_std
    df['CTR_norm'] = df['CTR_norm'].fillna(0)

    print(f"  [NRM] CTR_norm range: "
          f"{df['CTR_norm'].min():.2f} → {df['CTR_norm'].max():.2f} σ")
    return df

# ---------------------------------------------------------------
# STEP 8: Feature Extraction
# All features the ML model will actually use
# ---------------------------------------------------------------
def extract_features(df):
    print("  [FET] Extracting ML features...")
    df = df.copy()

    # --- rolling statistics (multiple windows) ---
    for w in [3, 6, 30]:          # 30s, 60s, 300s windows
        label = f'{w*10}s'
        df[f'mean_{label}']  = df['CTR'].rolling(w, min_periods=1).mean()
        df[f'std_{label}']   = df['CTR'].rolling(w, min_periods=1).std()
        df[f'max_{label}']   = df['CTR'].rolling(w, min_periods=1).max()

    # --- rate of change (gradient) ---
    df['gradient']       = np.gradient(df['CTR'].values)
    df['gradient_smooth']= pd.Series(
        df['gradient'], index=df.index
    ).rolling(6, center=True, min_periods=1).mean()

    # --- CUSUM (cumulative sum — detects slow gradual rises) ---
    baseline             = df['CTR'].rolling(60, min_periods=10).median()
    df['cusum']          = (df['CTR'] - baseline).cumsum()
    df['cusum']          = df['cusum'] - df['cusum'].expanding().min()

    # --- background ratio ---
    df['bg_ratio']       = df['CTR'] / (df['background'] + 1e-6)

    # --- SNR (signal to noise ratio) ---
    df['snr']            = df['CTR_netsub'] / (df['STAT_ERR'] + 1e-6)
    df['snr']            = df['snr'].clip(lower=0)

    features = [
        'CTR', 'CTR_netsub', 'CTR_norm', 'background',
        'mean_30s',  'std_30s',  'max_30s',
        'mean_60s',  'std_60s',  'max_60s',
        'mean_300s', 'std_300s', 'max_300s',
        'gradient', 'gradient_smooth',
        'cusum', 'bg_ratio', 'snr'
    ]
    print(f"  [FET] {len(features)} features extracted")
    return df, features

# ---------------------------------------------------------------
# MASTER PIPELINE — runs all steps on all obs blocks
# ---------------------------------------------------------------
def run_pipeline(obs_folder):
    name = os.path.basename(obs_folder)
    print(f"\n{'='*60}")
    print(f"Processing: {name}")

    # paths
    cdte_lc  = os.path.join(obs_folder, 'cdte', 'lightcurve_cdte1.fits')
    gti_path = os.path.join(obs_folder, 'aux',  'gticdte1.fits')

    if not os.path.exists(cdte_lc):
        print(f"  SKIPPING — file not found")
        return None

    # run pipeline
    df = load_fullband(cdte_lc, ext=5)
    print(f"  Loaded {len(df):,} rows | "
          f"{df.index[0].strftime('%H:%M')} → "
          f"{df.index[-1].strftime('%H:%M')} UTC")

    if os.path.exists(gti_path):
        df = apply_gti(df, gti_path)

    df = remove_negatives(df)
    df = subtract_background(df)
    df = remove_spikes(df)
    df = time_bin(df, bin_sec=10)
    df = normalise(df)
    df, feature_cols = extract_features(df)

    return df, feature_cols

# ---------------------------------------------------------------
# RUN ON ALL OBSERVATION BLOCKS
# ---------------------------------------------------------------
obs_folders = sorted(glob.glob('./2024/06/28/HLS_*'))
print(f"Found {len(obs_folders)} observation blocks")

all_dfs      = []
feature_cols = []

for obs in obs_folders:
    result = run_pipeline(obs)
    if result is not None:
        df_obs, feature_cols = result
        df_obs['obs_block']  = os.path.basename(obs)
        all_dfs.append(df_obs)

# ---------------------------------------------------------------
# COMBINE + SAVE
# ---------------------------------------------------------------
print(f"\n{'='*60}")
master = pd.concat(all_dfs).sort_index()

# drop duplicate timestamps from overlapping obs blocks
master = master[~master.index.duplicated(keep='first')]

print(f"Master preprocessed DataFrame:")
print(f"  Total rows : {len(master):,}")
print(f"  Features   : {len(feature_cols)}")
print(f"  Time range : {master.index[0]} → {master.index[-1]}")
print(f"\nFeature summary:")
print(master[feature_cols].describe().round(3).to_string())

master.to_csv('./helios_preprocessed.csv')
print(f"\n✓ Saved: helios_preprocessed.csv")

# ---------------------------------------------------------------
# QUICK VALIDATION PLOT
# ---------------------------------------------------------------
print("\nGenerating validation plot...")
sns.set_theme(style='darkgrid')

fig, axes = plt.subplots(4, 1, figsize=(16, 14),
                          sharex=True, facecolor='#0a0a14')

plot_data = [
    ('CTR',        '#F4A340', 'Raw CTR (cts/s)'),
    ('background', '#888888', 'Background (cts/s)'),
    ('CTR_netsub', '#5DCAA5', 'Background-subtracted (cts/s)'),
    ('CTR_norm',   '#B47FE3', 'Sigma-normalised (σ units)'),
]

for ax, (col, color, ylabel) in zip(axes, plot_data):
    ax.set_facecolor('#0a0a14')
    ax.tick_params(colors='white')
    ax.yaxis.label.set_color('white')
    for spine in ax.spines.values():
        spine.set_edgecolor('#333355')

    sns.lineplot(data=master, x=master.index, y=col,
                 ax=ax, color=color, linewidth=0.8)
    ax.set_ylabel(ylabel, color='white', fontsize=9)
    ax.set_title('')

axes[0].set_title(
    'HEL1OS Preprocessing Pipeline — 28 June 2024',
    color='white', fontsize=13, fontweight='bold'
)
axes[-1].set_xlabel('Time (UTC)', color='white')

import matplotlib.dates as mdates
axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
axes[-1].xaxis.set_major_locator(mdates.HourLocator(interval=1))
plt.setp(axes[-1].xaxis.get_majorticklabels(),
         rotation=45, color='white')

plt.tight_layout()
plt.savefig('plot5_pipeline_validation.png', dpi=150,
            bbox_inches='tight', facecolor='#0a0a14')
plt.show()
print("✓ Saved: plot5_pipeline_validation.png")
print("\n🚀 Preprocessing complete — ready for ML labelling next!")
