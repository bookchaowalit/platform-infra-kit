"""RIFE v4.26 frame interpolation network, for prod_ai.py (tool: smooth).

The network below is IFNet_HDv3 v4.26 from Practical-RIFE (Copyright (c) 2021
hzwer, MIT License, https://github.com/hzwer/Practical-RIFE) as packaged in
vs-rife (Copyright (c) 2021 HolyWu, MIT License,
https://github.com/HolyWu/vs-rife); trimmed to what prod_ai.py uses.
The weights (flownet_v4.26.pkl) come from the vs-rife "model" release and are
checked by SHA-256 in prod_ai.py.

MIT License: Permission is hereby granted, free of charge, to any person
obtaining a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including without
limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom
the Software is furnished to do so, subject to the following conditions: The
above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS
IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.
"""

import math

import torch
import torch.nn.functional as F
from torch import nn

MODULO = 64
TRAINING = ("teacher.", "caltime.")


def warp(img, flow, flow_div, grid):
    dtype = img.dtype
    flow = flow.float()
    flow = torch.cat([flow[:, 0:1] / flow_div[0], flow[:, 1:2] / flow_div[1]], 1)
    g = (grid + flow).permute(0, 2, 3, 1)
    out = F.grid_sample(
        img.float(), g, mode="bilinear", padding_mode="border", align_corners=True
    )
    return out.to(dtype)


def conv(cin, cout, k=3, stride=1, padding=1):
    return nn.Sequential(
        nn.Conv2d(cin, cout, k, stride, padding, bias=True), nn.LeakyReLU(0.2, True)
    )


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.cnn0 = nn.Conv2d(3, 16, 3, 2, 1)
        self.cnn1 = nn.Conv2d(16, 16, 3, 1, 1)
        self.cnn2 = nn.Conv2d(16, 16, 3, 1, 1)
        self.cnn3 = nn.ConvTranspose2d(16, 4, 4, 2, 1)
        self.relu = nn.LeakyReLU(0.2, True)

    def forward(self, x):
        x = self.relu(self.cnn0(x.clamp(0.0, 1.0)))
        x = self.relu(self.cnn1(x))
        x = self.relu(self.cnn2(x))
        return self.cnn3(x)


class ResConv(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.conv = nn.Conv2d(c, c, 3, 1, 1)
        self.beta = nn.Parameter(torch.ones((1, c, 1, 1)))
        self.relu = nn.LeakyReLU(0.2, True)

    def forward(self, x):
        return self.relu(self.conv(x) * self.beta + x)


class IFBlock(nn.Module):
    def __init__(self, cin, c):
        super().__init__()
        self.conv0 = nn.Sequential(conv(cin, c // 2, 3, 2, 1), conv(c // 2, c, 3, 2, 1))
        self.convblock = nn.Sequential(*(ResConv(c) for _ in range(8)))
        self.lastconv = nn.Sequential(
            nn.ConvTranspose2d(c, 4 * 13, 4, 2, 1), nn.PixelShuffle(2)
        )

    def forward(self, x, flow, scale):
        x = F.interpolate(x, scale_factor=1.0 / scale, mode="bilinear")
        if flow is not None:
            flow = (
                F.interpolate(flow, scale_factor=1.0 / scale, mode="bilinear") / scale
            )
            x = torch.cat((x, flow), 1)
        tmp = self.lastconv(self.convblock(self.conv0(x)))
        tmp = F.interpolate(tmp, scale_factor=scale, mode="bilinear")
        return tmp[:, :4] * scale, tmp[:, 4:5], tmp[:, 5:]


class IFNet(nn.Module):
    def __init__(self, scale=1.0):
        super().__init__()
        self.block0 = IFBlock(7 + 8, c=192)
        self.block1 = IFBlock(8 + 4 + 8 + 8, c=128)
        self.block2 = IFBlock(8 + 4 + 8 + 8, c=96)
        self.block3 = IFBlock(8 + 4 + 8 + 8, c=64)
        self.block4 = IFBlock(8 + 4 + 8 + 8, c=32)
        self.encode = Head()
        self.scale_list = [16 / scale, 8 / scale, 4 / scale, 2 / scale, 1 / scale]

    def forward(self, img0, img1, timestep, flow_div, grid, f0, f1):
        blocks = [self.block0, self.block1, self.block2, self.block3, self.block4]
        w0, w1 = img0, img1
        flow = mask = feat = None
        for i, block in enumerate(blocks):
            if flow is None:
                flow, mask, feat = block(
                    torch.cat((img0, img1, f0, f1, timestep), 1),
                    None,
                    self.scale_list[i],
                )
            else:
                wf0 = warp(f0, flow[:, :2], flow_div, grid)
                wf1 = warp(f1, flow[:, 2:4], flow_div, grid)
                fd, mask, feat = block(
                    torch.cat((w0, w1, wf0, wf1, timestep, mask, feat), 1),
                    flow,
                    self.scale_list[i],
                )
                flow = flow + fd
            w0 = warp(img0, flow[:, :2], flow_div, grid)
            w1 = warp(img1, flow[:, 2:4], flow_div, grid)
        mask = torch.sigmoid(mask)
        return w0 * mask + w1 * (1 - mask)


class Rife:
    """Make in-between frames for (1, 3, h, w) tensors with values 0-1."""

    def __init__(self, weights, h, w, scale=1.0, device="cuda", dtype=torch.float16):
        # weights_only=True: tensors only, no code from the pickle; the file is also
        # pinned by SHA-256 in prod_ai.py before it gets here.
        # nosemgrep: trailofbits.python.pickles-in-pytorch.pickles-in-pytorch
        state = torch.load(weights, map_location="cpu", weights_only=True)
        state = {
            k.replace("module.", ""): v for k, v in state.items() if "module." in k
        }
        # the checkpoint also holds training-only parts (teacher, caltime)
        state = {k: v for k, v in state.items() if not k.startswith(TRAINING)}
        net = IFNet(scale)
        net.load_state_dict(state, strict=True)
        self.net = net.eval().to(device, dtype)
        self.dtype, self.device, self.h, self.w = dtype, device, h, w
        step = max(MODULO, int(MODULO / scale))
        self.ph, self.pw = math.ceil(h / step) * step, math.ceil(w / step) * step
        self.flow_div = torch.tensor(
            [(self.pw - 1.0) / 2.0, (self.ph - 1.0) / 2.0], device=device
        )
        gx = torch.linspace(-1.0, 1.0, self.pw, device=device)
        gy = torch.linspace(-1.0, 1.0, self.ph, device=device)
        self.grid = torch.cat(
            [
                gx.view(1, 1, 1, self.pw).expand(-1, -1, self.ph, -1),
                gy.view(1, 1, self.ph, 1).expand(-1, -1, -1, self.pw),
            ],
            1,
        )

    @torch.inference_mode()
    def prepare(self, img):
        """Pad a frame and work out its features once; pass the result to between()."""
        img = F.pad(img.to(self.dtype), (0, self.pw - self.w, 0, self.ph - self.h))
        return img, self.net.encode(img)

    @torch.inference_mode()
    def between(self, a, b, t):
        (img0, f0), (img1, f1) = a, b
        timestep = torch.full(
            (1, 1, self.ph, self.pw), t, dtype=self.dtype, device=self.device
        )
        out = self.net(img0, img1, timestep, self.flow_div, self.grid, f0, f1)
        return out[:, :, : self.h, : self.w]
