"""Lossless, boot-only coding of QA128 indices in piece/lane planes."""
import numpy as np


def codes(plane, center):
    above = np.vstack([np.tile(center, (8, 1)), plane[:-8]])
    left = np.vstack([center, plane[:-1]])
    left[::8] = center
    predictors = [center, above, (above+left+2*center)//4, (above+left)//2]
    diff = (plane-np.array(np.broadcast_arrays(*predictors))+128) % 256 - 128
    residuals = (diff << 1) ^ (diff >> 31)
    lengths = np.array([((residuals >> k)+1+k).sum(axis=1) for k in range(8)])
    return residuals, lengths


def encode(indices, *, tune=False):
    """Choose each plane's predictor and Rice parameter; optionally tune its center."""
    assert indices.shape[0] == 736 and indices.min() >= 0 and indices.max() <= 255
    bits = bytearray()

    def put(x, n):
        bits.extend((x >> i) & 1 for i in reversed(range(n)))

    planes = np.split(indices.astype(np.int32), np.cumsum([48, 64, 64, 64, 64, 64]*2)[:-1])
    for plane in planes:
        center = np.median(plane, axis=0).astype(np.int32)
        if tune:
            # The median minimizes absolute error but Rice lengths change
            # in steps. The center is already an 8-bit field in the stream.
            choices = np.clip(center + np.arange(-16, 17, dtype=np.int32)[:, None], 0, 255)
            costs = [codes(plane, c)[1].min(axis=(0, 1)) for c in choices]
            center = choices[np.argmin(costs, axis=0), np.arange(len(center))]
        residuals, lengths = codes(plane, center)
        for j, c in enumerate(center):
            k, mode = divmod(int(lengths[:, :, j].argmin()), 4)
            put(int(c), 8)
            put(mode, 2)
            put(k, 3)
            for val in residuals[mode, :, j].tolist():
                bits.extend(bytes(val >> k))
                put(1, 1)
                put(val, k)
    return np.packbits(np.frombuffer(bits, dtype=np.uint8)).tobytes()
