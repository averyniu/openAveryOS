# openAveryOS

**An open-source desktop operating system for Chinese and international users — an Ubuntu 24.04 LTS base with a self-developed desktop layer, a deeply integrated local AI assistant, compatibility layers and an incremental patch system. Pick 简体中文 or English on first boot.**

[简体中文](README.md) | **English**

[![CI](https://github.com/averyniu/openAveryOS/actions/workflows/ci.yml/badge.svg)](https://github.com/averyniu/openAveryOS/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/averyniu/openAveryOS)](https://github.com/averyniu/openAveryOS/releases/latest)

Author: **Niu Zonghan (Avery)** · License: **GPL-3.0-or-later** (dual-licensed with a commercial option, see below)

![openAveryOS first-boot language picker — actual QEMU boot](docs/img/oobe-language.png)

*First boot asks you to pick 简体中文 or English; the whole desktop switches instantly. Actual QEMU boot capture of v7.3.5, not a mockup.*

![openAveryOS English desktop — actual QEMU boot](docs/img/desktop-qcow2.png)

*The English desktop after choosing English on first boot — actual QEMU boot capture of v7.3.5, not a mockup.*

---

## What is this?

openAveryOS is **not** a kernel written from scratch, and **not** a wallpaper-only "remix". It has two layers:

| Layer | Content | License |
|---|---|---|
| **Base** | Ubuntu 24.04 LTS (kernel, drivers, graphics stack, systemd) | Each component's original open-source license |
| **Self-developed layer** | Capsule dock desktop shell, Avery AI, App Forge, whiteboard, performance engine, cleaner, permission center, toolbox, settings, wallpaper & IME tools, patch system | **GPL-3.0-or-later, © Niu Zonghan (Avery)** |

Every source file in the self-developed layer carries an SPDX header (`GPL-3.0-or-later`).

## Highlights

- **First-boot language choice (new in 7.3.5)** — pick **简体中文 / English** on first boot; the entire desktop (capsule dock, launcher, settings, AI assistant, toolbox, This PC, whiteboard, installer…) switches instantly, and the system locale follows. Change it anytime in Settings → System → Language.
- **Avery AI, deeply integrated** — not a web wrapper. It can read/write files, run commands and operate the UI; connects to Doubao / Qwen / DeepSeek / Kimi / Zhipu, or **local models** (Ollama, LM Studio, vLLM) for offline use.
- **App Forge** — say "I need a class-seating chart tool" and get a runnable mini-app with a generated icon, inside the permission system.
- **Permission center** — first access to camera / mic / location / files / network / screen recording prompts for consent; revocable in Settings → Privacy.
- **Multi-page whiteboard** — pen / highlighter / eraser, PNG & PDF export, F11 fullscreen.
- **Wine compatibility layer** — one-click Wine 9 install; double-click `.exe` / `.msi` to run (64/32-bit PE and GUI apps tested on the Ubuntu base).
- **Capsule dock + unified shortcuts** — Super+A/S/W/B/T/E/, etc. (see `docs/SHORTCUTS.md`).
- **Incremental patches** — `.avgpatch` packages: `sudo avery-patch apply <file>` to upgrade without reinstalling; `rollback last` to revert.

## Download & try

- **Releases (recommended)**: [github.com/averyniu/openAveryOS/releases](https://github.com/averyniu/openAveryOS/releases/latest)
- **Full x86_64 images** in [Release v7.3.5](https://github.com/averyniu/openAveryOS/releases/tag/v7.3.5):
  - `openAveryOS-7.3.5-x86_64.iso` — live / install media (BIOS + UEFI)
  - `openAveryOS-7.3.5-x86_64.qcow2` — 20 GiB installed disk, ready for QEMU / cloud platforms
  - Both **verified by real QEMU boots** (first-boot language picker → auto-login into a full desktop).
- **VM recommendation**: 2 CPU cores · 3 GB RAM · 30 GB disk (VirtualBox / VMware / QEMU).
- **Run in the cloud without KVM or a display**: `bash cloud/run-cloud.sh` (Docker + Xvfb, same desktop entry point, automated 18-check smoke test with screenshots). See [cloud/README.md](cloud/README.md).

## Compatibility status (honest, unimplemented items marked)

| Category | Status | Notes |
|---|---|---|
| Native Linux apps | ✅ | Ubuntu 24.04 repos, `apt` / `.deb`, AppImage; Flatpak after `apt install flatpak` |
| Windows `.exe` | ✅ (Wine install required) | One-click Wine 9 (~300 MB, optional); tested with 64/32-bit PE and GUI programs |
| Android apps | ⚠️ layer implemented, APK not verified without binder | Waydroid one-click install; needs a kernel with binder; not verified in this container |
| Boot time | ⚠️ 120–160 s under pure software emulation | QEMU without KVM; real hardware (SSD + KVM / bare metal) expected faster, **not yet measured**, so no "30 s boot" claim |
| ARM64 | ⚠️ code-level adaptation | Architecture detection + capability matrix; images must be built on an arm64 Ubuntu 24.04 machine (`docs/MULTIARCH.md`, `docs/BUILD.md`) |

## Build from source

See `docs/BUILD.md` and `scripts/build-full-images.sh` (one-command full image build: debootstrap → ext4 image → GRUB → qcow2 + bootable ISO).

## Quality & engineering

- `scripts/selfcheck/verify.sh` — 8-step self-check (compile, pyflakes, shellcheck, entry syntax, audit, regression assertions).
- `scripts/audit.sh` — 7 static audits (command references, launchers, kernel param keys, XML, SPDX headers, duplicate shortcuts).
- **GitHub Actions CI** runs the full chain on every push / PR; `docs/CODE-REVIEW.md` defines the review standard; `scripts/git-hooks/pre-commit` is the local fast gate.
- Every fixed bug gets a regression assertion in `scripts/selfcheck/smoke2b.py`.

## Feedback

We are actively collecting real-user feedback (beta call): open an **Issue / Discussion** here, or comment on our Bilibili / X posts. Honest bug reports and error screenshots are the most valuable.

## License

**GPL-3.0-or-later + commercial dual licensing**: free for personal / student / internal enterprise use; redistribution must stay GPL-3.0 with source; closed-source redistribution / OEM preinstall / trademark use requires a commercial license ([LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md)). Community license full text: [LICENSE](LICENSE).

> Honesty note: the base is Ubuntu 24.04 LTS; the self-developed layer is original work. AI tooling assisted parts of the development and is recorded as such in the project logs.