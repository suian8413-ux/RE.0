"""3D U-Net for multi-class tooth voxel segmentation."""

import torch
from torch import nn


def infer_in_channels(state_dict, default: int = 1) -> int:
    """从 state_dict 推断输入通道数（第一层卷积 weight.shape[1]）。

    2026-10-07 加凹度通道后，权重可能是 1 通道（旧）或 2 通道（新）。与其让
    调用方各自写死，不如让权重自己说话——旧权重仍可加载比对。
    """
    key = "encoders.0.double_conv.layers.0.weight"
    if key in state_dict:
        return int(state_dict[key].shape[1])
    for k, v in state_dict.items():          # 兜底：找第一个 5 维卷积核
        if k.endswith(".weight") and getattr(v, "ndim", 0) == 5:
            return int(v.shape[1])
    return default


class DoubleConv3D(nn.Module):
    """Two consecutive Conv3d -> BatchNorm3d -> ReLU blocks."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv3d(in_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm3d(out_channels),
            nn.ReLU(inplace=True),
            nn.Conv3d(out_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm3d(out_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.layers(x)


class EncoderBlock3D(nn.Module):
    """Encoder block that returns both its feature map and pooled feature map."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.double_conv = DoubleConv3D(in_channels, out_channels)
        self.pool = nn.MaxPool3d(kernel_size=2, stride=2)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        features = self.double_conv(x)
        return features, self.pool(features)


class DecoderBlock3D(nn.Module):
    """Transpose-convolution upsampling followed by skip fusion and double conv."""

    def __init__(self, in_channels: int, skip_channels: int, out_channels: int) -> None:
        super().__init__()
        self.up = nn.ConvTranspose3d(
            in_channels,
            out_channels,
            kernel_size=2,
            stride=2,
        )
        self.double_conv = DoubleConv3D(out_channels + skip_channels, out_channels)

    def forward(self, x: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        x = self.up(x)
        x = torch.cat((x, skip), dim=1)
        return self.double_conv(x)


class UNet3D(nn.Module):
    """Four-level 3D U-Net for 15-class (background + 14 FDI teeth) voxel segmentation.

    Note: the constructor defaults are legacy. Training uses explicit
    `UNet3D(in_channels=2, out_channels=15, base_channels=16)` with 128^3
    inputs (occupancy + concavity), see src/train/trainer.py.
    """

    def __init__(
        self,
        in_channels: int = 1,
        out_channels: int = 15,
        base_channels: int = 8,
    ) -> None:
        super().__init__()

        encoder_channels = [
            base_channels,
            base_channels * 2,
            base_channels * 4,
            base_channels * 8,
        ]

        self.encoders = nn.ModuleList()
        current_channels = in_channels
        for channels in encoder_channels:
            self.encoders.append(EncoderBlock3D(current_channels, channels))
            current_channels = channels

        self.bottleneck = DoubleConv3D(
            encoder_channels[-1],
            encoder_channels[-1] * 2,
        )

        decoder_specs = [
            (encoder_channels[-1] * 2, encoder_channels[-1], encoder_channels[-1]),
            (encoder_channels[-1], encoder_channels[-2], encoder_channels[-2]),
            (encoder_channels[-2], encoder_channels[-3], encoder_channels[-3]),
            (encoder_channels[-3], encoder_channels[-4], encoder_channels[-4]),
        ]
        self.decoders = nn.ModuleList(
            DecoderBlock3D(in_channels, skip_channels, out_channels_)
            for in_channels, skip_channels, out_channels_ in decoder_specs
        )
        self.output = nn.Conv3d(encoder_channels[0], out_channels, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        encoder_features = []
        for encoder in self.encoders:
            features, x = encoder(x)
            encoder_features.append(features)

        x = self.bottleneck(x)
        for decoder, skip in zip(self.decoders, reversed(encoder_features)):
            x = decoder(x, skip)

        return self.output(x)


if __name__ == "__main__":
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = UNet3D(in_channels=1, out_channels=9, base_channels=16).to(device)
    inputs = torch.randn(1, 1, 256, 256, 256, device=device)

    with torch.no_grad():
        outputs = model(inputs)

    parameter_count = sum(parameter.numel() for parameter in model.parameters())
    memory_allocated = (
        torch.cuda.memory_allocated(device=device) if device.type == "cuda" else 0
    )

    print(f"device: {device}")
    print(f"output shape: {tuple(outputs.shape)}")
    print(f"total parameters: {parameter_count:,}")
    print(f"GPU memory allocated: {memory_allocated / 1024**2:.2f} MB")
