import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns
import os

df = pd.read_csv('./helios_master_clean.csv',
                 parse_dates=['time_utc'],
                 index_col='time_utc')
print(f"Loaded {len(df):,} rows")
print(f"Columns: {list(df.columns)}")
print(f"Time range: {df.index[0]} → {df.index[-1]}")
print(f"\nCTR_cdte stats:\n{df['CTR_cdte'].describe().round(2)}")
print(f"\nCTR_czt  stats:\n{df['CTR_czt'].describe().round(2)}")

sns.set_theme(style="darkgrid", palette="muted")
sns.set_context("notebook", font_scale=1.1)

fig, axes = plt.subplots(2, 1, figsize=(16, 8),
                          sharex=True,
                          facecolor='#0f0f1a')

for ax in axes:
    ax.set_facecolor('#0f0f1a')
    ax.tick_params(colors='white')
    ax.yaxis.label.set_color('white')
    ax.xaxis.label.set_color('white')
    ax.title.set_color('white')
    for spine in ax.spines.values():
        spine.set_edgecolor('#333355')

# --- CdTe panel ---
ax1 = axes[0]
sns.lineplot(data=df, x=df.index, y='CTR_cdte',
             ax=ax1, color='#F4A340', linewidth=0.7,
             label='CdTe  1.8–90 keV')
ax1.fill_between(df.index,
                  df['CTR_cdte'] - df['ERR_cdte'],
                  df['CTR_cdte'] + df['ERR_cdte'],
                  alpha=0.15, color='#F4A340')
ax1.set_ylabel('Count rate  (cts/s)', color='white')
ax1.set_title('HEL1OS Light Curve — 28 June 2024', color='white',
               fontsize=14, fontweight='bold')
ax1.legend(facecolor='#1a1a2e', labelcolor='white', framealpha=0.7)

# --- CZT panel ---
ax2 = axes[1]
sns.lineplot(data=df, x=df.index, y='CTR_czt',
             ax=ax2, color='#E05C5C', linewidth=0.7,
             label='CZT  20–150 keV')
ax2.fill_between(df.index,
                  df['CTR_czt'] - df['ERR_czt'],
                  df['CTR_czt'] + df['ERR_czt'],
                  alpha=0.15, color='#E05C5C')
ax2.set_ylabel('Count rate  (cts/s)', color='white')
ax2.set_xlabel('Time (UTC)', color='white')
ax2.legend(facecolor='#1a1a2e', labelcolor='white', framealpha=0.7)

# format x axis as HH:MM
ax2.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
ax2.xaxis.set_major_locator(mdates.HourLocator(interval=1))
plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, color='white')

plt.tight_layout()
plt.savefig('plot1_fullday.png', dpi=150,
            bbox_inches='tight', facecolor='#0f0f1a')
plt.show()
print("✓ Saved: plot1_fullday.png")

# Plot 2 — Log scale (makes small flares visible)
fig, axes = plt.subplots(2, 1, figsize=(16, 8),
                          sharex=True,
                          facecolor='#0f0f1a')

for ax in axes:
    ax.set_facecolor('#0f0f1a')
    ax.tick_params(colors='white')
    ax.yaxis.label.set_color('white')
    ax.xaxis.label.set_color('white')
    ax.title.set_color('white')
    for spine in ax.spines.values():
        spine.set_edgecolor('#333355')

# only plot positive values on log scale
df_pos = df[(df['CTR_cdte'] > 0) & (df['CTR_czt'] > 0)].copy()

ax1 = axes[0]
sns.lineplot(data=df_pos, x=df_pos.index, y='CTR_cdte',
             ax=ax1, color='#F4A340', linewidth=0.6,
             label='CdTe  1.8–90 keV')
ax1.set_yscale('log')
ax1.set_ylabel('Count rate  log(cts/s)', color='white')
ax1.set_title('HEL1OS — Log Scale (reveals faint flares)',
               color='white', fontsize=14, fontweight='bold')
ax1.legend(facecolor='#1a1a2e', labelcolor='white', framealpha=0.7)

ax2 = axes[1]
sns.lineplot(data=df_pos, x=df_pos.index, y='CTR_czt',
             ax=ax2, color='#E05C5C', linewidth=0.6,
             label='CZT  20–150 keV')
ax2.set_yscale('log')
ax2.set_ylabel('Count rate  log(cts/s)', color='white')
ax2.set_xlabel('Time (UTC)', color='white')
ax2.legend(facecolor='#1a1a2e', labelcolor='white', framealpha=0.7)

ax2.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
ax2.xaxis.set_major_locator(mdates.HourLocator(interval=1))
plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, color='white')

plt.tight_layout()
plt.savefig('plot2_logscale.png', dpi=150,
            bbox_inches='tight', facecolor='#0f0f1a')
plt.show()
print("✓ Saved: plot2_logscale.png")

# Plot 3 — Rolling mean (smoothed, easier to see trends)
# smooth with 60-second rolling mean
df['CTR_cdte_smooth'] = df['CTR_cdte'].rolling(60, center=True,
                                                  min_periods=10).mean()
df['CTR_czt_smooth']  = df['CTR_czt'].rolling(60, center=True,
                                                  min_periods=10).mean()

fig, ax = plt.subplots(figsize=(16, 5), facecolor='#0f0f1a')
ax.set_facecolor('#0f0f1a')
ax.tick_params(colors='white')
ax.yaxis.label.set_color('white')
ax.xaxis.label.set_color('white')
ax.title.set_color('white')
for spine in ax.spines.values():
    spine.set_edgecolor('#333355')

# raw (faint)
sns.lineplot(data=df, x=df.index, y='CTR_cdte',
             ax=ax, color='#F4A340', linewidth=0.4,
             alpha=0.3, label='CdTe raw')
# smoothed (bold)
sns.lineplot(data=df, x=df.index, y='CTR_cdte_smooth',
             ax=ax, color='#F4A340', linewidth=1.8,
             label='CdTe 60s rolling mean')

sns.lineplot(data=df, x=df.index, y='CTR_czt',
             ax=ax, color='#E05C5C', linewidth=0.4,
             alpha=0.3, label='CZT raw')
sns.lineplot(data=df, x=df.index, y='CTR_czt_smooth',
             ax=ax, color='#E05C5C', linewidth=1.8,
             label='CZT 60s rolling mean')

ax.set_ylabel('Count rate  (cts/s)', color='white')
ax.set_xlabel('Time (UTC)', color='white')
ax.set_title('HEL1OS — Smoothed Light Curve (60s rolling mean)',
              color='white', fontsize=14, fontweight='bold')
ax.legend(facecolor='#1a1a2e', labelcolor='white',
           framealpha=0.7, ncol=2)
ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
ax.xaxis.set_major_locator(mdates.HourLocator(interval=1))
plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, color='white')

plt.tight_layout()
plt.savefig('plot3_smoothed.png', dpi=150,
            bbox_inches='tight', facecolor='#0f0f1a')
plt.show()
print("✓ Saved: plot3_smoothed.png")

#  Auto-detect potential flare times
# (anything > 3 sigma above baseline)
baseline  = df['CTR_cdte'].rolling(600, center=True,
                                     min_periods=60).median()
std_roll  = df['CTR_cdte'].rolling(600, center=True,
                                     min_periods=60).std()
threshold = baseline + 3 * std_roll

flare_mask = df['CTR_cdte'] > threshold
flare_times = df.index[flare_mask]

if len(flare_times) > 0:
    print(f"\n⚡ Potential flare activity detected at:")
    # group consecutive times into events
    gaps = pd.Series(flare_times).diff() > pd.Timedelta('2min')
    event_starts = flare_times[np.where(gaps)[0]]
    for t in event_starts[:10]:
        print(f"   {t.strftime('%Y-%m-%d %H:%M:%S')} UTC")
else:
    print("\n  No obvious flares detected — quiet Sun day")
    print("  (This is fine — we still have the pipeline working!)")
plt.show()