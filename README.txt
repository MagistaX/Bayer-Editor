KOSAI BAYER MASTER 10.2 Experimental
Windows 11 x64  /  Camera RAW to Bayer DNG

Getting started
Extract this entire archive to a new writable folder. Double-click Start.bat.
On first launch the script uses uv, downloads it from PyPI if needed, and
sets up Python 3.12 and an isolated .venv. Initial setup requires internet.
Photos are processed locally. To move the app, extract a fresh copy elsewhere.

1. Select Add photos (Ctrl+O) or drop your camera RAW files into the window.
2. Select a queue item to preview it. Use the mouse wheel to zoom and drag to
   pan. Double-click to toggle zoom or click Fit. Hold to compare shows the
   unadjusted preview. Remove only removes an item from the queue.
3. Set the tone and detail controls. Type a number in a value box for precise
   adjustments. Reset all resets the adjustment values, including Global
   Strength, while retaining your export options.
4. Choose a resolution, profile and destination. Export processes the entire
   queue with shared tone and detail settings. Each photo gets its own adaptive calibration.
   Stop after current photo finishes the active file. Existing files are never
   overwritten. Repeated exports receive a numeric suffix.

Version 10.2 Experimental
Brightness and Low Contrast affect only the photo preview and histogram.
Low Contrast (0 to 100%) lifts shadows and compresses bright values before
the display clips them. A shared RGB multiplier keeps channel ratios intact.
Try +2 EV and 70% to examine a backlit scene. Reset view zeros both.
Clipped sensor or decoder information cannot be restored by this control.
Brightness is measured in stops. Zero restores the
unmodified display. The range is -2 to +6 EV in 0.1 EV increments.
Hold Alt before or during a drag for one tenth of normal motion on
the horizontal sliders and EQ graph. Use numeric boxes for exact values.

Preview rendering
Dragging and idle rendering use the same preview size, up to 1800 pixels
on the long side. A background worker keeps the latest pending change.
Heavy edits can reduce the frame rate. Export analyzes the full sensor grid
and does not depend on a completed preview.

White balance
Temperature and Tint are relative offsets from each photo's As Shot white
balance. Zero on both keeps the original setting. Move Temperature right
for warmth or left for cool tones. Move Tint right for magenta or left
for green. These units are relative, not Kelvin. The RGB preview estimates
the result. Export sets the DNG AsShotNeutral tag using the camera matrix.
Choose As Shot in the RAW developer to use it. A custom white balance in
the developer can override it. WB alone does not change Bayer sample values.
The output filename includes WB offsets when either is nonzero.

Soft Retinex pyramid
The seven residuals now come from a separate soft log illumination field.
It uses the two bilateral scales followed by a resolution-dependent Gaussian
filter. The 32% local log term used by tone and grading is excluded here.
The original tone thresholds and grading coordinates stay independent of EQ.
Illumination in Layers displays the soft source. Sensor measurements still
guide noise, saturation, edge and brightness-order protection.
Shadows sets the overall lift. Shadow Punch adjusts the signed contrast
contribution within that lift, from 0% to 300% before soft limiting.
Set Shadows to 75, leave DETAIL at zero and EQ at 100% across all bands.
Compare Punch at 0%, 100% and 150%.
Punch has no effect when Shadows is zero. RX102 identifies this build
and P indicates Punch in the output filename.

SHA-256 verification
Compare the ZIP hash with the value in the release message before opening.
In PowerShell run Get-FileHash .\Kosai-Bayer-Master-v10.2-Experimental.zip -Algorithm SHA256
After extraction double-click Verify.bat to check the 14 shipped files
against SHA256SUMS.txt. This excludes downloaded dependencies, extra files
and the manifest itself. These checksums are not digital signatures.

Retinex Grading
The three wheels target Shadows, Midtones and Highlights. Drag to set
hue and saturation or paste a six-digit HEX code with or without # and
press Enter. Invalid entries revert to the previous color. Double-click
a wheel for neutral. Drag the Mix and Light sliders beneath each HEX field.
Hold Alt for finer control. Mix sets tint strength, Light changes zone exposure
in hundredths of a stop from -100 to +100. Neutral gray adds no tint.
The HEX code selects a tint, not an absolute target pixel value.
Blending softens transitions. Positive Balance extends the highlight
zone and negative Balance extends the shadow zone. Reset clears grading.

Hover over Grading Masks in Layers to inspect the zone weights. White
means full influence. The three weights sum to one. The reference is the
original full-frame Retinex illumination field. The 10th, 50th and 90th
percentiles set the scale with a minimum separation for flat scenes.
Tone, EQ, white and black shoulders do not move the grading zones.
Grading is applied after tone and scaling, with a single gain for both
green samples. It is embedded in the Bayer values. CG in the output name
identifies the grading settings. The preview uses RGB. Camera calibration,
demosaicing and the DNG reader may affect the rendered color.

Laplacian EQ
Turn on Band Preview to display a single signed layer while dragging a
Gain or Blur point. A fixed scale per band makes changes in amplitude
visible even when the main Detail and Shadows controls are at zero.
Mid-gray means zero contribution. Release to return to the adjusted photo.
The preview toggle starts off and has no effect on export. Hovering a
layer in the inspector still shows the pre-Gain analysis.
The EQ button hides or shows the panel. Click Gain or Blur to edit that
curve. You can also type directly into either row. Double-click a graph
column to reset that parameter. Reset EQ restores both curves.
Gain is green. Blur is blue and ranges from 0% to 100% independently
per band. Zero leaves the new soft source unchanged. Blur filters signed
coefficients before reconstruction and does not blur the original photo.
It acts on both Detail and Shadow Punch. BL in the filename records all
seven values when any blur is active. At 100% the Gaussian sigma is 2.5
pixels at that pyramid level. Coarser levels cover much larger distances.
Below 20% the filter blends gradually into the unfiltered band.
For softer texture, start with Blur 40 to 65% on bands 1 to 3. Blur can
lower a halo peak while widening its footprint. If a wide rim remains,
reduce Gain on bands 5 to 7. Compare with the same preview brightness.
Bands 1 to 7 progress from fine to coarse. Each value multiplies the
adaptive weight before reconstruction and limiting. 0% mutes a band,
100% keeps its original weight and 1000% multiplies it by ten before limiting. Calibration is held
fixed while adjusting the EQ. The curve connects seven discrete controls.
DETAIL and Shadow Punch both use bands 1-7.
Set at least one Detail amount or Shadows above zero to see a change.
Muting all bands leaves the Retinex base lift.
The EQ applies to the whole queue. The seven Retinex band inspection layers show
the filtered bands after Full preview settles. Check Detail gain or Tone gain for the combined effect.
Try 55, 95, 145, 215, 185, 120 and 85 with Midtones at 70.

Shoulders
White shoulder now rolls off above 32% of linear peak brightness. Black
shoulder lifts below 17%. The central interval remains unchanged. At 100,
neutral 1.0 maps to about 0.503 and 0 maps to 0.035. This lifts black
intentionally. Try White 55 and Black 30 first. Curves are applied after
scaling. The white roll-off cannot recover clipped detail.

Under TONE, try Highlights 80 and Shadows 65 with all other amounts at zero.
The H and S readouts are adaptive illumination thresholds in stops.
Highlights compresses the bright part of a two-scale log illumination field.
Local measurements retain small specular highlights. The roll-off extends
to white. Where one channel clips and all WB channels approach white, the
exporter gently neutralizes the cell to reduce color casts. This cannot
restore lost scene detail. Saturated colored light may still show artifacts.
The Shadows slider uses an edge-aware log illumination estimate.
At strong boundaries, a monotonic curve limits spill between the dark and
bright sides. A separate edge mask and a flat-area check reduce halos.
All seven bands contribute to automatic shadow texture. Set the three
DETAIL sliders to zero to isolate this effect.
Shadows uses an iterative correction to reduce local contrast reversals
between neighboring cells. Very high Detail and EQ settings can still
produce ringing. Try a flat EQ and zero Detail to isolate tonal changes.
Shadows uses a sensor-referenced lower bound for the illumination
threshold so dim scenes do not lose their shadow range as exposure falls.
The lift ceiling adapts from 3.5 to 4.5 EV. A bounded local contrast
correction protects mid-scale structure in dim frames. Intentionally
dark scenes may need a lower Shadows value. Start at 50 and inspect at
100% zoom. No slider can restore signals recorded below sensor black.
The Highlights gain calculation is unchanged from 9.4. A seven-band pyramid
uses image size, per-band contrast and measured noise to control local
detail. The base lift remains active at low signal, which can reveal noise.
With Black shoulder at zero, sensor black stays black. The standalone DETAIL controls are optional.
Global Strength affects only DETAIL. Shadows has independent compensation.

Both preview and export derive the exposure maps from the original mosaic.
The preview applies reduced maps after decoding.
Export applies the full cell gains directly to Bayer data. Saturation, white
neutralization, demosaicing and third-party display profiles can differ.

Layer inspector
Use Layers in the canvas toolbar to show or hide the left rail. Scroll the
rail in a small window. Hover over a thumbnail to fade to its map in 185 ms.
Move away to restore the photo at the same pan and zoom.

Illumination shows the estimated Retinex lighting field on a relative gray
scale. Tone gain shows the active Retinex Highlights and Shadows only.
Detail gain combines the three detail controls and Global Strength.
Cyan brightens and amber darkens. Gray marks zero gain. Color intensity
is capped at 4.50 EV for Tone and 0.22 EV for Detail for visualization.
The guide image behind the colors is for orientation. Gain maps exclude
shoulders, output scaling, quantization, and final clipping.
Band 1 through Band 7 show the adaptive Laplacian components from fine to
coarse, after Blur and before Gain and tonal masks. Thumbnails show unsigned
strength. On hover, light and dark indicate positive and negative residuals.
Mid-gray represents zero detail. Contrast is normalized per band, so avoid
comparing absolute strength between bands. Analysis layers stay available
even when the adjustments are zero.

Linear preview
The canvas shows linear values with optional preview brightness.
This can look dark. The histogram follows the photo preview. Diagnostic
overlays and the canvas do not change export. The reduced preview uses
approximate blending. Inspect the exported image at full resolution.

Folder memory
The last import and output folders are remembered separately in per-user Qt
settings (Kosai / Bayer Master). Use source folder saves each DNG next to its
source. Choose folder still starts in your last custom destination. Paths on
disconnected drives may be unavailable. Check the destination before export.

Global Strength
Start with Highlights 20, Midtones 30 and Shadows 15 under DETAIL.
Try 150–200% first. 300% triples the
detail contribution in log exposure before gain, rounding and clipping.
0% bypasses detail while retaining the three amounts. A zero amount stays
zero at every strength. No effect is applied if all three amounts are zero.
The TONE section operates independently. Its Shadows control retains its own
adaptive texture compensation. Global Strength does not multiply this effect.
High settings can exaggerate noise, edge halos and clipping. Inspect the DNG
at full resolution in your editor. The zoomable preview uses a reduced image
with a linear display. The histogram represents this preview.

Output
Bayer DNG is the only export format. It preserves a 2 x 2 CFA for downstream
demosaicing. The input must be a supported, calibrated Bayer RAW. Raster
images, X-Trans and already demosaiced Linear DNG sources are unsupported.
Only the active area is processed. Odd borders are trimmed to complete cells.
Native size and zero adjustments preserve supported sensor sample values.
Upscaler and Downscaler are independent. Kosai picks the direction for
each photo based on target pixel count. Native size bypasses both.
These are export settings. The canvas uses the same preview at all sizes.
Lanczos 4 (default) preserves crisp edges but can ring. Bicubic gives a
smoother transition. Bilinear favors softness and speed. Downscaling uses
a Gaussian prefilter for these three methods. Area, for reduction only,
averages the footprint of each output sample. All methods sample the four
CFA positions independently with phase compensation. Resizing may cause color
aliasing. The 16-bit container does not add captured precision or optical detail.
The DNG stores a single color matrix, white balance and sensor levels. Vendor
profiles, lens corrections, previews and EXIF are not fully preserved.
Keep your original RAW files.

Adobe destinations on Windows
Select Save DNG only, Photoshop or Lightroom below the output panel.
Choose the export folder as usual. If automatic discovery fails, locate
the installed desktop application's .exe when prompted. Cancel stops the
export before writing files. Use the ... button to change the saved path.
Kosai sends the completed DNG paths to the executable at the end of the
queue. Failed or unprocessed items are excluded. Large command lines are
split into groups. Check Camera Raw or confirm Import in Lightroom as
needed. The application version, catalog and active dialogs determine how
the request is handled. No catalog is edited directly. A successful launch
does not verify import. If a file is missing, use Open output folder and
open or import the saved DNGs manually.

Kosai Linear embeds a straight profile tone curve, zero baseline exposure
and a request to avoid automatic black rendering. Standard omits those hints.
The selected profile affects metadata. Adobe can override it during rendering.
KL and Std identify the profile in the file name. D lists highlight, midtone
and shadow detail amounts. G is Global Strength. H, S, W and B are tone values.
OpenCV uses runtime CPU dispatch. SIMD identifies an available instruction
set. Actual acceleration depends on the operation and processor.

Tested with Qt offscreen and LibRaw on Linux using a Sony A7 III sample and
synthetic Bayer data. Windows startup and Adobe rendering remain unverified.


Background reading
Paris, Hasinoff and Kautz. Local Laplacian Filters, 2011.
https://people.csail.mit.edu/hasinoff/pubs/ParisEtAl11-lapfilters.pdf
https://www.ucl.ac.uk/research-innovation/case-studies/2014/dec/new-photo-and-special-effects-processing-photographers
Kosai uses its own implementation. It does not reproduce Lightroom.
