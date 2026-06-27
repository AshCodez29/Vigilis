from astropy.io import fits
import glob

# pick one lightcurve file to inspect
test_file = './2024/06/28/HLS_20240628_012537_38051sec_lev1_V111/cdte/lightcurve_cdte1.fits'

print("=" * 60)
print(f"Inspecting: {test_file}")
print("=" * 60)

with fits.open(test_file) as hdul:
    # show all extensions
    hdul.info()
    print()

    # inspect each extension
    for i, ext in enumerate(hdul):
        print(f"\n--- Extension {i}: {ext.name} ---")

        # print key header items
        for key in ['TELESCOP', 'INSTRUME', 'MJDREFI', 'MJDREFF',
                    'TSTART', 'TSTOP', 'TIMEUNIT', 'TIMESYS']:
            if key in ext.header:
                print(f"  {key}: {ext.header[key]}")

        # print column names if it's a table
        if hasattr(ext, 'columns') and ext.columns:
            print(f"  Columns: {ext.columns.names}")
            print(f"  Rows: {len(ext.data)}")

            # print first 3 rows of data
            import pandas as pd
            df = pd.DataFrame(ext.data.tolist(),
                              columns=ext.columns.names)
            print(df.head(3).to_string())