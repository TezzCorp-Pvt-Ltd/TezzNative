"""PyTorch reference for benchmarks/tezz/dense_classifier.tn."""
import torch

from classifier_reference import ClassifierFixture, run

BATCH = 32
MAX_STEPS = 48
VALIDATION_FOLD = 1000
TARGET_LOSS = 0.2
RATE = 0.5
PARAMETER_SHAPES = {"w1": (8, 16), "b1": (16,), "w2": (16, 4), "b2": (4,)}


def make_batch(fold):
    seed = (101 + fold * 239) & 65535
    features = []
    labels = []
    for row in range(BATCH):
        label = (row + fold * 3) % 4
        labels.append([float(col == label) for col in range(4)])
        sample = []
        for col in range(8):
            seed = (seed * 25173 + 13849) & 65535
            feature = ((seed >> 8) - 128) / 128
            sample.append(feature + (1.75 if col % 4 == label else 0))
        features.append(sample)
    return torch.tensor(features, dtype=torch.float32), torch.tensor(labels, dtype=torch.float32)


def forward(parameters, x):
    hidden = torch.addmm(parameters["b1"], x, parameters["w1"])
    return torch.addmm(parameters["b2"], hidden.relu(), parameters["w2"])


if __name__ == "__main__":
    fixture = ClassifierFixture("dense_classifier", BATCH, MAX_STEPS, VALIDATION_FOLD,
                               TARGET_LOSS, RATE, PARAMETER_SHAPES, make_batch, forward)
    raise SystemExit(run(fixture, __doc__))
