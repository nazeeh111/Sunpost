# Future contact-screen measurements

This is an empty instrument template. No exposures have been made. Measure a
complete run for a single build. Copy observations.csv elsewhere before filling
it in. Leave the released drawings untouched. The grid uses 1-based event
indices from schedule.csv. Pixels start at top left from the diffuser side.

Use the ordinary front sheet and identical gap with three rear positives.
The two extra positives are calibration spares, substituting for the data
sheet on matched assemblies. Match their support, ink, diffuser and hood.
The black sheet has no active opening. The clear sheet opens the active
rectangle. Both follow the rear film mirror convention. Keep a fixed
non-see-through diffusing screen on every assembly. Observe only that screen.
Never look or aim a camera through these films at the Sun.

Measure simultaneous area averages over a full pixel. Record linear cd/m² at
the same magnification and gain, with black level removed. Record total and
shaded for the code, clear and clear_shaded for the clear reference, black and
black_shaded for the black reference. In each shaded reading, block the direct
beam only and keep the diffuse field as close to unchanged as possible.
Reject clipped data, cloud transients and unmatched references. Capture
flat fields and register to the physical pixel boundaries independently
of the expected artwork. Log time, gap, alignment, shade and illuminances
with the raw images. The tool cannot infer any of them.

Use only the bare two-mask display. The mixer or a third mask requires a
different calibration model. The correction uses clear fraction 0.88
and optical density 3.2 unless overridden. Measure local
film samples. Record each independent repeat in its own complete CSV.
