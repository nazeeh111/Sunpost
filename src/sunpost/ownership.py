"""Program an exclusive address partition. The same codebook works for any bits."""

import numpy as np

from .capacity import ExactRows, capacity, disjoint_decoders
from .design import Design, Incompatible, design, preflight
from .encode import Mask, quality, report, train_rows
from .joint import allocation
from .optics import kernels, pad_counts, vignette


def partition(job, H, labels):
    owner = np.asarray(labels)
    if (
        not job.binary
        or owner.dtype.kind not in "iu"
        or owner.shape != (H.shape[1],)
        or not np.all((0 <= owner) & (owner < len(job.events)))
    ):
        raise ValueError("Supply one valid zero-based owner per tile and binary or dithered frames")
    if not ExactRows(H, job.search.error).accepts(range(len(H)), owner):
        raise Incompatible(
            "The exclusive assignment misses at least one frame's direct-light budget"
        )
    return owner


def encode_assigned(job, nominal, train, labels):
    # Check both matrices independently. Original input rows may differ by
    # fractions of an ulp in their sums. Compare exact normalized dyadics.
    owners = partition(job, train, labels)
    partition(job, nominal, labels)
    words, idx = np.unique(job.y.T, axis=0, return_inverse=True)
    return Mask(words[:, owners].astype(bool), idx.reshape(job.targets.shape[1:]))


def assign(job, base=None, labels=None, *, oversample=4):
    """Use a selected geometry or the normal search. Never change imported pupils."""
    if not job.binary:
        raise ValueError("The exclusive compiler requires binary or dithered artwork")
    samples = preflight(job)
    p = design(job, oversample=oversample).plate if base is None else base.plate
    q, mu = p.mount.project(job.vectors)
    pad = pad_counts(p, q)
    if base is not None:
        ref = pad_counts(p, p.mount.project(base.job.vectors)[0])
        if base.job.size != job.size or not np.array_equal(ref, pad):
            raise Incompatible(
                "The requested size or aperture coverage differs from the reference plate"
            )
    if (
        np.any((np.array(job.size) + 2 * pad) * p.pitch + 8 > np.asarray(job.search.max_plate_mm))
        or p.feature < job.search.min_feature_mm - 1e-12
        or p.aperture < job.search.min_feature_mm
        or p.pitch - p.aperture < job.search.min_feature_mm
    ):
        raise Incompatible("The selected plate violates a fabrication limit")
    for v, _ in samples:
        sq, cosines = p.mount.project(v)
        if vignette(p, sq, pad).any() or np.min(cosines) < np.cos(
            np.radians(job.search.max_incidence_deg)
        ):
            raise Incompatible("A hold leaves the selected plate's usable field")
    diagnostics = []
    H = kernels(p, q, job.radii, oversample=oversample, diagnostics=diagnostics)
    train = train_rows(job, p, oversample, samples=samples)
    method = "supplied"
    if labels is None:
        method = "highest response"
        labels = disjoint_decoders(train)[1]
        try:
            encode_assigned(job, H, train, labels)
        except Incompatible:
            method = "balanced ownership"
            labels = allocation(train)["owners"]
    mask = encode_assigned(job, H, train, labels)
    owners = np.asarray(labels)
    region = owners[None, :] == np.arange(len(H))[:, None]
    actual = report(job, p, mask, H, mu)
    robust = report(job, p, mask, train, mu)
    nom = quality(job, actual)
    exp = quality(job, robust)

    def complete(matrix):
        c = capacity(matrix, job.search.error, job.y)
        if c["upper"] < len(H):
            raise ArithmeticError("Ownership contradicts the upper bound")
        c.update(
            greedy_lower=c["lower"],
            lower=len(H),
            constructive_indices=list(range(len(H))),
            certified_owner_min_hit=float((region * matrix).sum(1).min()),
        )
        return c

    stats = dict(
        mode="ownership",
        nominal=nom,
        expected=exp,
        frames=actual,
        training_frames=robust,
        refinement=oversample,
        negative_mass=max(diagnostics),
        fill=p.fill,
        open_fraction=float(mask.raster().mean()),
        meets=nom["meets"] and exp["meets"],
        assignment=dict(
            method=method,
            owners=owners.tolist(),
            nominal_hits=(region * H).sum(1).tolist(),
            expected_hits=(region * train).sum(1).tolist(),
        ),
        capacity=complete(train),
        nominal_capacity=complete(H),
    )
    return Design(job, p, mask, H, train, stats)
