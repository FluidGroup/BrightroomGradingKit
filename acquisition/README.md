# Lightroom acquisition

`plan.json` defines 920 export conditions on 15 synthetic sources, including a historical input for version overlap. The generated suite is developed-RGB SDR, not camera RAW or HDR. Calibration and validation sources are separate. `make-plan.py` reproduces the plan; case IDs depend on source, parameters and repeat number. Inspect its conditions before changing them, and freeze the plan once capture starts.

The **8-condition smoke capture has been exported and audited** in `studies/gk3-smoke`; the 920-condition full capture is registered in `studies/gk3-sdr`. Output metadata confirms Lightroom Classic 16.0 and Camera Raw settings version 19.0; historical references used 15.6. Process Version is explicitly requested as 15.4. Actual Camera Raw settings version is recorded from output metadata. Exported controls are audited rather than assuming the installed version behaves like the historical one.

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
3. Run **Library > Plug-in Extras > Export prepared Brightroom references**.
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

## Compact curve and primary study

The follow-up study [gk4-curves-primaries](../studies/gk4-curves-primaries/provenance.json)
was exported using Lightroom Classic 16.1 with Camera Raw settings 19.1 and
Process Version 15.4. Its 241 conditions cover two 128 × 64 developed RGB
charts. The 16.1 smoke rerun first matched the decoded 16-bit pixels of
all eight registered 16.0 smoke exports. The smoke rerun was a local check
and contributes no extra registrations.

Use a fresh run directory, a separate research catalog and a new study ID
for a repeat. The first command prints the frozen plan digest. The command
after the comment requires a completed Lightroom job using the same plug-in
steps as above.

```sh
python3 scripts/curve_primary_plan.py | shasum -a 256
python3 scripts/acquire.py prepare .tmp/curves-repeat --curves-primaries \
  --catalog '/absolute/path/to/Research.lrcat'
# Run GradingKitCapture.lrplugin in Lightroom Classic.
python3 scripts/acquire.py register .tmp/curves-repeat --study curves-repeat
python3 scripts/references.py verify
```

The plan SHA-256 is `fc4db47f84f812aa002676c41ff45b85d60f217807e6b31828e92e71745400a3`.
Each split has its own neutral export and a distinct source hash. The
[measurement report](../docs/calibration/curves-and-primaries.md) explains
which cases were used for fitting and which cases were set aside.

## Contrast and metering studies

The [contrast study](../studies/gk5-contrast/provenance.json) contains 263
exports from 71 sources. The [metering study](../studies/gk5-contrast-meter/provenance.json)
adds 200 exports from 94 sources. Both use tagged 128 × 64 RGB inputs,
Lightroom Classic 16.1, Camera Raw settings 19.1 and Process Version 15.4.
The [contrast report](../docs/calibration/contrast.md) explains the splits
and the paired-neutral comparisons.

For a repeat, run each job separately with the research catalog open.
Unregister the first copy of the plug-in before loading the second job.
Keep the original study IDs for the frozen captures.

```sh
python3 scripts/acquire.py prepare .tmp/contrast-repeat --contrast \
  --catalog '/absolute/path/to/Research.lrcat'
# Run the contrast job's GradingKitCapture.lrplugin in Lightroom Classic.
python3 scripts/acquire.py register .tmp/contrast-repeat --study contrast-repeat

python3 scripts/acquire.py prepare .tmp/meter-repeat --contrast-meter \
  --catalog '/absolute/path/to/Research.lrcat'
# Run the meter job's GradingKitCapture.lrplugin in Lightroom Classic.
python3 scripts/acquire.py register .tmp/meter-repeat --study meter-repeat
python3 scripts/references.py verify
```

`scripts/contrast_plan.py` defines both case lists. The acquisition tests
compare the plan digests, source splits and parent links to the registered
records. Each provenance file identifies the exact generator revision by
SHA-256. The metering extension preserves the original contrast charts.

## Work without Lightroom

The frozen corpus, generated calibration models and Brightroom rendering can be used without an Adobe installation. macOS/Xcode are currently needed for the supplied ImageIO/Core Image comparator and Brightroom rendering path; this is not a claim of Linux rendering support.

Use Brightroom's existing A10 runner for controls it supports (root README), or render your own feature/backend to 16-bit ICC-tagged TIFF/PNG files named by case ID, with matching neutral/parent outputs. Compare them using:

```sh
python3 scripts/compare-study.py replay--basic /path/to/candidate-images .tmp/comparison-001
# Limit to one or more cases while iterating:
python3 scripts/compare-study.py STUDY /path/to/candidate-images .tmp/comparison-002 --case CASE_ID
```

The comparator reports absolute error and parent-relative response in Float32 extended-linear Display-P3. Missing candidates, missing parents and render failures are inconclusive and return a nonzero exit code. Grain requires additional distribution/frequency analysis; pixelwise error alone is insufficient. No compatibility threshold is assigned automatically.

## Capture audit notes

All 920 requested conditions were captured and registered. The full study has 694 calibration, 211 validation and 15 neutral/control cases. Target-by-target membership is in `studies/gk3-sdr/target-coverage.json`.

Forty-two nonneutral Vignette exports omit the requested zero-valued Highlights control because Amount is positive or Style is Paint Overlay. The audit records `omittedInactiveSettings`; only a missing **zero** in these inactive contexts is accepted. Missing active values, changed values and missing nonzero requests still fail registration. This matches [Adobe's documented applicability](https://helpx.adobe.com/lightroom-classic/desktop/process-and-develop-photos/retouch-photos.html): Highlights applies only to negative Amount in Highlight/Color Priority styles. Three explicitly authored Highlights=75 probes in Paint Overlay retain the value but are marked `inactiveRequestedControls`; they must not be treated as evidence that this control affects Paint Overlay pixels.

The first strict audit and every original export remain in the local acquisition workspace. Portable source bytes, requested/resolved settings, ICC and omission records are retained in the study. Brightroom's neutral and Exposure +1 replay completed with two renders/comparisons and zero processing failures; the measured Exposure mismatch is retained, not presented as compatibility.

## Bitmap Highlights and Shadows

Use a dedicated research catalog. Choose a fresh job directory and a
unique study name for each repeat. The [frozen plan](../scripts/light_plan.py)
covers 21 synthetic RGB sources with 570 conditions.

```sh
python3 scripts/acquire.py prepare .tmp/light-repeat --light \
  --catalog '/absolute/path/to/Research.lrcat'
# Run this job's GradingKitCapture.lrplugin in Lightroom Classic.
python3 scripts/acquire.py register .tmp/light-repeat --study light-repeat
python3 scripts/references.py verify
```
