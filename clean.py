# clean.py
# ---------------------------------------------------------------
# HEL1OS Level-1 light curve extractor + cleaner
# Reads all 4 observation blocks, extracts CdTe full-band (Ext 5)
# and CZT full-band, cleans, merges, saves to CSV
# ---------------------------------------------------------------

from astropy.io import fits
import pandas as pd
import numpy as np
import glob
import os

# ---------------------------------------------------------------
# STEP 1: Find all observation folders
# ---------------------------------------------------------------
base = './2024/06/28'
obs_folders = sorted(glob.glob(f'{base}/HLS_*'))
print(f"Found {len(obs_folders)} observation blocks:")
for f in obs_folders:
    print(f"  {os.path.basename(f)}")

# ---------------------------------------------------------------
# STEP 2: Function to load one lightcurve FITS file
# ---------------------------------------------------------------
def load_lightcurve(fits_path, band_ext=5):
    """
    Load a specific energy band extension from a lightcurve FITS file.
    band_ext=5 → full band (1.8–90 keV for CdTe, or equivalent for CZT)
    Returns a clean DataFrame with columns: time_utc, MJD, CTR, STAT_ERR
    """
    with fits.open(fits_path) as hdul:

        # safety check — use last extension if band_ext doesn't exist
        actual_ext = min(band_ext, len(hdul) - 1)
        ext        = hdul[actual_ext]
        band_name  = ext.name

        data = ext.data
        df   = pd.DataFrame({
            'MJD'      : data['MJD'].astype(float),
            'time_utc' : data['ISOT'].astype(str),
            'CTR'      : data['CTR'].astype(float),
            'STAT_ERR' : data['STAT_ERR'].astype(float),
        })

        df['time_utc'] = pd.to_datetime(df['time_utc'],
                                         format='ISO8601',
                                         utc=True)
        df = df.set_index('time_utc').sort_index()
        df.attrs['band'] = band_name

    return df

# ---------------------------------------------------------------
# STEP 3: Function to clean one DataFrame
# ---------------------------------------------------------------
def clean_lc(df, label=""):
    original_len = len(df)

    # 3a. remove negative or zero-error rows (detector off / bad data)
    df = df[df['CTR'] >= 0]
    after_neg = len(df)

    # 3b. remove cosmic ray spikes
    #     a spike = CTR more than 5 sigma above rolling 5-minute median
    window = 300   # 300 seconds = 5 minutes
    roll_med = df['CTR'].rolling(window, center=True,
                                  min_periods=30).median()
    roll_std = df['CTR'].rolling(window, center=True,
                                  min_periods=30).std()

    spike_mask = df['CTR'] > (roll_med + 5 * roll_std)

    # BUT: don't remove real flare peaks — only isolated single spikes
    # a real flare lasts >60 seconds; a cosmic ray is 1–2 rows
    # so only flag spikes that are isolated (neighbours are normal)
    isolated = spike_mask & (~spike_mask.shift(1, fill_value=False)) \
                           & (~spike_mask.shift(-1, fill_value=False))

    df.loc[isolated, 'CTR']      = np.nan
    df.loc[isolated, 'STAT_ERR'] = np.nan
    n_spikes = isolated.sum()
    after_spikes = df['CTR'].notna().sum()

    # 3c. interpolate short gaps (≤ 10 seconds)
    df['CTR']      = df['CTR'].interpolate(method='time', limit=10)
    df['STAT_ERR'] = df['STAT_ERR'].interpolate(method='time', limit=10)

    # 3d. drop any remaining NaNs (long gaps stay as gaps — don't fake data)
    df = df.dropna(subset=['CTR', 'STAT_ERR'])
    final_len = len(df)

    print(f"\n  [{label}]")
    print(f"    Original rows  : {original_len:,}")
    print(f"    After neg filter: {after_neg:,}")
    print(f"    Spikes removed : {n_spikes}")
    print(f"    Final rows     : {final_len:,}")
    print(f"    Time range     : {df.index[0]} → {df.index[-1]}")

    return df

# ---------------------------------------------------------------
# STEP 4: Loop through all obs blocks, load + clean both detectors
# ---------------------------------------------------------------
all_cdte = []
all_czt  = []

for obs in obs_folders:
    obs_name = os.path.basename(obs)
    print(f"\n{'='*60}")
    print(f"Processing: {obs_name}")

    # --- CdTe full band (extension 5: 1.8–90 keV) ---
    cdte_path = os.path.join(obs, 'cdte', 'lightcurve_cdte1.fits')
    if os.path.exists(cdte_path):
        df_cdte = load_lightcurve(cdte_path, band_ext=5)
        df_cdte = clean_lc(df_cdte, label=f"CdTe {obs_name[-19:-11]}")
        df_cdte['detector'] = 'CdTe'
        df_cdte['obs_block'] = obs_name
        all_cdte.append(df_cdte)

    # --- CZT full band (last extension) ---
    czt_path = os.path.join(obs, 'czt', 'lightcurve_czt1.fits')
    if os.path.exists(czt_path):
        df_czt = load_lightcurve(czt_path, band_ext=5)
        df_czt = clean_lc(df_czt, label=f"CZT  {obs_name[-19:-11]}")
        df_czt['detector'] = 'CZT'
        df_czt['obs_block'] = obs_name
        all_czt.append(df_czt)

# ---------------------------------------------------------------
# STEP 5: Combine all blocks into two master DataFrames
# ---------------------------------------------------------------
print(f"\n{'='*60}")
print("Combining all blocks...")

master_cdte = pd.concat(all_cdte).sort_index()
master_czt  = pd.concat(all_czt).sort_index()

# rename CTR column to be detector-specific before merging
master_cdte = master_cdte.rename(columns={
    'CTR'     : 'CTR_cdte',
    'STAT_ERR': 'ERR_cdte'
})
master_czt = master_czt.rename(columns={
    'CTR'     : 'CTR_czt',
    'STAT_ERR': 'ERR_czt'
})

# merge on time index (nearest second)
master = pd.merge_asof(
    master_cdte[['MJD','CTR_cdte','ERR_cdte']].reset_index(),
    master_czt[['CTR_czt','ERR_czt']].reset_index(),
    on='time_utc',
    tolerance=pd.Timedelta('2s'),
    direction='nearest'
).set_index('time_utc')

print(f"\nMaster DataFrame:")
print(f"  Total rows : {len(master):,}")
print(f"  Columns    : {list(master.columns)}")
print(f"  Time range : {master.index[0]} → {master.index[-1]}")
print(f"\nFirst 5 rows:")
print(master.head())
print(f"\nBasic stats:")
print(master[['CTR_cdte','CTR_czt']].describe().round(3))

# ---------------------------------------------------------------
# STEP 6: Save
# ---------------------------------------------------------------
out_path = './helios_master_clean.csv'
master.to_csv(out_path)
print(f"\n✓ Saved clean data to: {out_path}")
print(f"  File size: {os.path.getsize(out_path)/1e6:.1f} MB")