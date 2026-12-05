"""PyTorch reference for benchmarks/tezz/cnn_classifier.tn."""
import torch
from torch.nn import functional as F

from classifier_reference import ClassifierFixture, run

BATCH = 16
PARAMETER_SHAPES = {"w1": (4, 1, 3, 3), "b1": (4,), "w2": (64, 4), "b2": (4,)}


def make_batch(fold):
    seed = (101 + fold * 239) & 65535
    images = []
    labels = []
    for sample in range(BATCH):
        label = (sample + fold * 3) % 4
        labels.append([float(col == label) for col in range(4)])
        stroke = 1 + 4 * (label % 2) + (sample // 4 + fold) % 2
        image = []
        for y in range(8):
            for x in range(8):
                seed = (seed * 25173 + 13849) & 65535
                pixel = ((seed >> 8) - 128) / 256
                axis = x if label < 2 else y
                image.append(pixel + (1.5 if stroke <= axis < stroke + 2 else 0))
        images.append(image)
    return (torch.tensor(images, dtype=torch.float32).view(BATCH, 1, 8, 8),
            torch.tensor(labels, dtype=torch.float32))


def forward(parameters, x):
    conv = F.conv2d(x, parameters["w1"], parameters["b1"], padding=1)
    features = F.max_pool2d(conv.relu(), 2, stride=2).flatten(start_dim=1)
    return torch.addmm(parameters["b2"], features, parameters["w2"])


if __name__ == "__main__":
    fixture = ClassifierFixture("cnn_classifier", BATCH, 48, 1000, 0.05, 0.25,
                               PARAMETER_SHAPES, make_batch, forward)
    raise SystemExit(run(fixture, __doc__))
