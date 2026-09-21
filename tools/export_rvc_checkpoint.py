#!/usr/bin/env python3
import argparse
import json
import os
import sys

import torch


def main() -> None:
    parser = argparse.ArgumentParser(description="Export an Applio training checkpoint for inference.")
    parser.add_argument("--applio-root", required=True)
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--epoch", type=int, required=True)
    parser.add_argument("--step", type=int, required=True)
    args = parser.parse_args()

    root = os.path.abspath(args.applio_root)
    os.chdir(root)
    sys.path.insert(0, root)

    from rvc.train.process.extract_model import extract_model
    from rvc.train.utils import HParams

    config_path = os.path.join(root, "logs", args.model_name, "config.json")
    with open(config_path, "r", encoding="utf-8") as handle:
        hps = HParams(**json.load(handle))

    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    extract_model(
        ckpt=checkpoint["model"],
        sr=hps.data.sample_rate,
        name=args.model_name,
        model_path=args.output,
        epoch=args.epoch,
        step=args.step,
        hps=hps,
        vocoder="HiFi-GAN",
    )


if __name__ == "__main__":
    main()
