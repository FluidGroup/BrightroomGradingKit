# Lightroom acquisition

`plan.json` defines 920 export conditions on 15 synthetic sources, including a historical input for version overlap. The generated suite is developed-RGB SDR, not camera RAW or HDR. Calibration and validation sources are separate. `make-plan.py` reproduces the plan; case IDs depend on source, parameters and repeat number. Inspect its conditions before changing them, and freeze the plan once capture starts.

This acquisition has **not been exported from Lightroom yet**. A 8-condition smoke job should be exported and audited before executing all 920 conditions. The installed Lightroom Classic reported version 16.0 during preparation; historical references used 15.6. Process Version is explicitly requested as 15.4. Actual Camera Raw settings version is recorded from output metadata. Exported controls are audited rather than assuming the installed version behaves like the historical one.

From the repository root, prepare each run into a fresh directory:

```sh
python3 scripts/acquire.py prepare .tmp/capture-smoke-001 --smoke \
  --catalog '/absolute/path/to/Research.lrcat'
python3 scripts/acquire.py prepare .tmp/capture-full-001 \
  --catalog '/absolute/path/to/Research.lrcat'
```

The command compiles the standalone Swift generators and metadata tools with Xcode, generates tagged 16-bit Display-P3 charts, embeds the requested XMP into distinct TIFF copies, and checks every copy's decoded pixels. Sources and authored packets are hash-bound. The job's catalog path must match exactly; choose a research catalog, or a known empty catalog. The generated plugin only imports its prepared paths and exports them; it never edits existing catalog photos, scans devices, writes back source metadata, or deletes files. It refuses previously imported inputs and existing export directories.

In **Lightroom Classic**:

1. Open the exact catalog named by the job.
2. Open **File > Plug-in Manager**, choose **Add**, and select the run's `GradingKitCapture.lrplugin` directory.
3. Run **File > Plug-in Extras > Export prepared Brightroom references** (some versions expose Plug-in Extras under Library).
4. Wait for the acquisition-complete dialog. `exports/acquisition.log` records each imported/exported case and final count.

Then audit and register from this repository:

```sh
python3 scripts/acquire.py register .tmp/capture-smoke-001 --study gk3-smoke
# After smoke settings are confirmed, execute the full plugin and register it:
python3 scripts/acquire.py register .tmp/capture-full-001 --study gk3-sdr
python3 scripts/references.py verify
```

Registration checks completion, input/packet/prepared TIFF hashes, original dimensions, opaque 16-bit ProPhoto RGB, output metadata and profile hashes, applied settings and requested neutral/active controls. New output fields are checked against the matching source's neutral. Capture-version metadata is retained. A changed setting produces `audit.json` and rejects the entire import; resolve the diagnostic and acquire a fresh run rather than weakening validation to make a job pass. Failed inspections and captures are retained. Re-running registration creates a new inspection directory; it never replaces a frozen study.

The eight smoke conditions cover neutral inputs, Exposure, TIFF White Balance, a nonidentity master curve, Color Calibration and Grain (including a repeat of the same catalog photo). They check capture plumbing, not final reproduction accuracy. Some dependent controls may be normalized or omitted by Lightroom; diagnose those against real exports before the full run.

Only registered source/output TIFFs, authored/resolved XMP, ICC, parent links and provenance enter `assets/` and `studies/`. Prepared copies, catalogs, plugin jobs, compiled tools and acquisition workspaces remain under ignored `.tmp/`. No archive is committed. Keep the live acquisition workspace until registration is verified.

## Work without Lightroom

The frozen corpus, generated calibration models and Brightroom rendering can be used without an Adobe installation. macOS/Xcode are currently needed for the supplied ImageIO/Core Image comparator and Brightroom rendering path; this is not a claim of Linux rendering support.

Use Brightroom's existing A10 runner for controls it supports (root README), or render your own feature/backend to 16-bit ICC-tagged TIFF/PNG files named by case ID, with matching neutral/parent outputs. Compare them using:

```sh
python3 scripts/compare-study.py replay--basic /path/to/candidate-images .tmp/comparison-001
# Limit to one or more cases while iterating:
python3 scripts/compare-study.py STUDY /path/to/candidate-images .tmp/comparison-002 --case CASE_ID
```

The comparator reports absolute error and parent-relative response in Float32 extended-linear Display-P3. Missing candidates, missing parents and render failures are inconclusive and return a nonzero exit code. Grain requires additional distribution/frequency analysis; pixelwise error alone is insufficient. No compatibility threshold is assigned automatically.
