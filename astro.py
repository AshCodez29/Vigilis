from astropy.io import fits
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import seaborn as sns
import glob
import os

# STEP 1: Define the 5 energy bands from your actual FITS file
# from your explore.py output — these are the exact extension names
CDTE_BANDS = {
    'Ext 1 (5–20 keV)'    : {'ext': 1, 'center':  12.5},
    'Ext 2 (20–30 keV)'   : {'ext': 2, 'center':  25.0},
    'Ext 3 (30–40 keV)'   : {'ext': 3, 'center':  35.0},
    'Ext 4 (40–60 keV)'   : {'ext': 4, 'center':  50.0},
    'Ext 5 (1.8–90 keV)'  : {'ext': 5, 'center':  45.9},  # full band
}

# energy band center values for y-axis (in keV)
BAND_CENTERS  = [12.5, 25.0, 35.0, 50.0, 45.9]
BAND_LABELS   = ['5–20 keV', '20–30 keV', '30–40 keV',
                  '40–60 keV', '1.8–90 keV (full)']

# STEP 2: Load all energy bands from ONE observation block
# (use the longest one — 38051 seconds = ~10.5 hours)
obs_path = './2024/06/28/HLS_20240628_012537_38051sec_lev1_V111/cdte/lightcurve_cdte1.fits'

print(f"Loading multi-band data from:")
print(f"  {os.path.basename(obs_path)}\n")

band_dfs = []

with fits.open(obs_path) as hdul:
    for ext_idx, (band_label, info) in enumerate(CDTE_BANDS.items(), start=1):
        ext  = hdul[info['ext']]
        data = ext.data

        df = pd.DataFrame({
            # WITH THIS:
            'time_utc' : pd.to_datetime(
                [x.decode('utf-8').strip() if isinstance(x, bytes) else str(x).strip()
                for x in data['ISOT']],
                format='ISO8601', utc=True
            ),
            'CTR'      : data['CTR'].astype(float),
            'STAT_ERR' : data['STAT_ERR'].astype(float),
            'band'     : band_label,
            'center_kev': info['center'],
        })
        df = df.set_index('time_utc').sort_index()

        # clean: remove negatives
        df = df[df['CTR'] >= 0]

        # remove isolated spikes (cosmic rays)
        roll_med = df['CTR'].rolling(300, center=True, min_periods=30).median()
        roll_std = df['CTR'].rolling(300, center=True, min_periods=30).std()
        spike    = df['CTR'] > (roll_med + 5 * roll_std)
        isolated = spike & (~spike.shift(1, fill_value=False)) \
                         & (~spike.shift(-1, fill_value=False))
        df.loc[isolated, 'CTR'] = np.nan
        df['CTR'] = df['CTR'].interpolate(method='time', limit=10)
        df = df.dropna(subset=['CTR'])

        band_dfs.append(df)
        print(f"  Loaded {band_label}: {len(df):,} rows")

# STEP 3: Bin to 60-second intervals
# (reduces noise, makes heatmap readable)
print("\nBinning to 60-second intervals...")

binned = []
for df in band_dfs:
    b = df['CTR'].resample('60s').mean()   # 60-second mean
    binned.append(b)
    print(f"  {df['band'].iloc[0][:20]}: {len(b)} time bins")

# STEP 4: Build the 2D matrix for the heatmap
# rows    = energy bands (5)
# columns = time bins
# values  = count rate

# align all bands to common time index
common_index = binned[0].index
for b in binned[1:]:
    common_index = common_index.intersection(b.index)

matrix = np.array([b.reindex(common_index).values for b in binned])
# matrix shape: (5 bands, N time bins)

print(f"\nHeatmap matrix shape: {matrix.shape}")
print(f"  → {matrix.shape[0]} energy bands × {matrix.shape[1]} time bins")
print(f"  Time range: {common_index[0]} → {common_index[-1]}")

# STEP 5: Background subtract each band
# (makes flares pop out clearly)
matrix_bgsub = np.copy(matrix)
for i in range(matrix.shape[0]):
    # rolling background = 10-minute median
    s = pd.Series(matrix[i])
    background = s.rolling(10, center=True, min_periods=3).median()
    matrix_bgsub[i] = matrix[i] - background.values

# clip negative residuals to 0
matrix_bgsub = np.clip(matrix_bgsub, 0, None)

# STEP 6: Plot 1 — Raw spectrogram
sns.set_theme(style='dark')

time_labels = [t.strftime('%H:%M') for t in common_index]
# show only every 30th label (every 30 minutes)
tick_step   = 30
tick_pos    = list(range(0, len(time_labels), tick_step))
tick_labels = [time_labels[i] for i in tick_pos]

fig, axes = plt.subplots(2, 1, figsize=(18, 10),
                          facecolor='#0a0a14')

for ax in axes:
    ax.set_facecolor('#0a0a14')

# --- RAW ---
ax1 = axes[0]
im1 = ax1.imshow(
    matrix,
    aspect='auto',
    origin='lower',
    cmap='inferno',          # dark=low, yellow/white=high → perfect for flares
    norm=mcolors.LogNorm(   # log scale makes faint flares visible
        vmin=max(0.1, np.nanpercentile(matrix, 5)),
        vmax=np.nanpercentile(matrix, 99.5)
    )
)
cbar1 = plt.colorbar(im1, ax=ax1, pad=0.01)
cbar1.set_label('Count rate (cts/s)', color='white', fontsize=11)
cbar1.ax.yaxis.set_tick_params(color='white')
plt.setp(cbar1.ax.yaxis.get_ticklabels(), color='white')

ax1.set_yticks(range(len(BAND_LABELS)))
ax1.set_yticklabels(BAND_LABELS, color='white', fontsize=9)
ax1.set_xticks(tick_pos)
ax1.set_xticklabels(tick_labels, color='white', fontsize=8, rotation=45)
ax1.set_ylabel('Energy Band', color='white', fontsize=12)
ax1.set_title('HEL1OS CdTe — Time-Energy Spectrogram  |  28 June 2024  |  RAW',
               color='white', fontsize=13, fontweight='bold', pad=10)
ax1.tick_params(axis='both', colors='white')

# --- BACKGROUND SUBTRACTED ---
ax2 = axes[1]
im2 = ax2.imshow(
    matrix_bgsub,
    aspect='auto',
    origin='lower',
    cmap='plasma',
    norm=mcolors.LogNorm(
        vmin=max(0.1, np.nanpercentile(matrix_bgsub[matrix_bgsub > 0], 10)),
        vmax=np.nanpercentile(matrix_bgsub, 99.5)
    ) if matrix_bgsub.max() > 0 else None
)
cbar2 = plt.colorbar(im2, ax=ax2, pad=0.01)
cbar2.set_label('Excess count rate (cts/s)', color='white', fontsize=11)
cbar2.ax.yaxis.set_tick_params(color='white')
plt.setp(cbar2.ax.yaxis.get_ticklabels(), color='white')

ax2.set_yticks(range(len(BAND_LABELS)))
ax2.set_yticklabels(BAND_LABELS, color='white', fontsize=9)
ax2.set_xticks(tick_pos)
ax2.set_xticklabels(tick_labels, color='white', fontsize=8, rotation=45)
ax2.set_ylabel('Energy Band', color='white', fontsize=12)
ax2.set_xlabel('Time (UTC — 28 June 2024)', color='white', fontsize=12)
ax2.set_title('HEL1OS CdTe — Background Subtracted  |  Flare emission only',
               color='white', fontsize=13, fontweight='bold', pad=10)
ax2.tick_params(axis='both', colors='white')

plt.tight_layout(pad=2)
plt.savefig('plot4_spectrogram.png', dpi=150,
            bbox_inches='tight', facecolor='#0a0a14')
plt.show()
print("\n✓ Saved: plot4_spectrogram.png")

# STEP 7: Print any bright spots (potential flare times)
print("\n--- Scanning for elevated emission ---")

# look at the full-band row (index 4) after background subtraction
fullband     = matrix_bgsub[4]  # 1.8–90 keV full band
threshold    = np.nanpercentile(fullband, 95)
bright_times = common_index[fullband > threshold]

if len(bright_times) > 0:
    print(f"⚡ Elevated emission (top 5%) detected at:")
    gaps  = pd.Series(bright_times.astype(np.int64)).diff() \
              > pd.Timedelta('5min').value
    for t in bright_times[:5]:
        print(f"   {t.strftime('%Y-%m-%d %H:%M')} UTC")
else:
    print("   Quiet sun — no significant elevation found")
    print("   (Your spectrogram will still show the energy structure beautifully)")

plt.legend()
plt.show()
