# proton-ge-custom-x86-64-v3

自动通过 GitHub Actions 追踪上游 [`GloriousEggroll/proton-ge-custom`](https://github.com/GloriousEggroll/proton-ge-custom)，在官方 **SteamRT4 SDK** 容器中以 **x86-64-v3** 指令集优化编译，并参考 [`archlinuxcn/repo`](https://github.com/archlinuxcn/repo) 的打包规范同步产出 Arch Linux `.pkg.tar.zst` 安装包与通用 `.tar.gz` 压缩包。

## 仓库结构

```text
.
├── .github/workflows/build.yml     # 自动追踪上游 + ccache 持久化 + SteamRT4 编译 + Arch 打包 + 发布 Release
├── scripts/
│   ├── audit_and_patch_v3.py       # 扫描全部编译相关文件并安全注入 x86-64-v3，输出审计报告与 diff
│   └── check_upstream.sh           # 获取上游最新 Release Tag 并校验是否已发布
└── packaging/arch/
    ├── PKGBUILD                    # 参考 archlinuxcn/repo 规范编写（!strip 防 PE 崩溃）
    ├── user_settings.py            # 默认用户配置（纳入 backup 数组）
    ├── launcher.sh                 # CLI 启动辅助脚本（/usr/bin/proton-ge-custom-v3）
    ├── pam_limits.conf             # esync nofile 上限（独立命名，避免文件冲突）
    └── lilac.yaml                  # 参考 archlinuxcn/repo 的 lilac 自动维护配置
```

## x86-64-v3 编译检查与注入策略

CI 每次拉取上游源码后，都会运行 `scripts/audit_and_patch_v3.py` 扫描 `Makefile`、`Makefile.in`、`configure.sh` 及全部 `make/rules-*.mk`：

1. **`Makefile.in` (`x86_64_CFLAGS`)**：将 `-march=nocona` 升级为 `-march=x86-64-v3`（保留 `-mcmodel=small -mtune=core-avx2 -mfpmath=sse`）。该变量会通过 `make/rules-common.mk`、`rules-meson.mk`、`rules-cmake.mk`、`rules-autoconf.mk`、`rules-configure.mk`、`rules-winemaker.mk` 自动传递到全部 64 位 Unix 与 Windows 组件（Wine、DXVK、vkd3d-proton、FFmpeg、dav1d 等）。
2. **`make/rules-cargo.mk` (Rust/Cargo 组件)**：Cargo 不继承 `x86_64_CFLAGS`，因此通过 `CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUSTFLAGS` 与 `CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS` 仅对 64 位 Rust 目标注入 `-C target-cpu=x86-64-v3`。
3. **刻意保留项（不强加 `x86-64-v3`）**：
   - **`i386_CFLAGS`**：GCC/Clang 对 32 位目标（`-m32`/`i686`）不支持 `-march=x86-64-v3`；此外 Win32 PE 仅保证 4 字节栈对齐，在 32 位 MinGW PE 上开启 AVX/AVX2 会导致 32 位游戏/DXVK 崩溃，因此保留 `-mstackrealign -march=nocona -mtune=core-avx2 -mfpmath=sse`。
   - **`aarch64_CFLAGS` / `arm64ec_CFLAGS`**：ARM64 专用标志，保持原样。
4. **不在 `make` 命令行覆盖 `x86_64_CFLAGS`**：直接在构建前修补 `Makefile.in`，避免命令行覆盖导致各组件追加的 include 路径丢失。

## ccache 与 Cargo 跨次缓存加速

- 通过 `actions/cache@v4` 持久化 `CCACHE_DIR`（`${{ runner.temp }}/ccache`）与 `CARGO_HOME`，配合 `configure.sh --enable-ccache` 自动挂载进 SteamRT4 容器。
- 在 `${CCACHE_DIR}/ccache.conf` 中写入 `max_size = 5.0G`、`compression = true`、`compression_level = 6`、`hash_dir = false` 及 `sloppiness` 参数，保证容器内 `ccache` 稳定读取配置、提升跨版本命中率，同时避免触发 GitHub Actions 10GB 仓库缓存上限。
- 每次编译结束后自动将 `ccache -s` 命中统计输出到 GitHub Actions Summary（即使编译中途失败也会打印统计，方便排查）。

## 参考 `archlinuxcn/repo` 的打包细节

- 安装路径：`/usr/share/steam/compatibilitytools.d/proton-ge-custom-v3/`，与原版 `proton-ge-custom-bin` 互不冲突，可共存。
- **规避 `pestrip` 崩溃**：遵循 `archlinuxcn/repo#4699` 的修复经验，设置 `options=('!strip' 'emptydirs' '!debug')`，仅在 `build()` 中对经 `file` 校验为 `ELF` 的 `files/bin/wine*` 执行温和 strip，绝不触碰 Wine 内置 PE 文件（如 `ntoskrnl.exe`）。
- 保留 `user_settings.py` 到 `backup` 数组，升级不覆盖用户自定义环境变量。
- `arch=('x86_64')` 保证标准 Arch Linux 系统无需修改 `/etc/pacman.conf` 即可直接 `pacman -U` 安装（运行机器 CPU 需支持 `x86-64-v3`，可通过 `/lib/ld-linux-x86-64.so.2 --help | grep x86-64-v3` 验证）。

## 快速开始

1. 将本仓库推送到你的 GitHub 账号，并将 `packaging/arch/PKGBUILD` 和 `packaging/arch/lilac.yaml` 中的 `OWNER` 替换为你的 GitHub 用户名。
2. 在 GitHub 仓库的 **Actions** 页面手动触发 **Build Proton-GE (x86-64-v3)**，或等待每日定时任务自动检测上游新版本。
3. 编译完成后，从 **Releases** 下载：
   - Arch Linux：`sudo pacman -U proton-ge-custom-v3-bin-*.pkg.tar.zst`
   - 通用 Linux：解压 `GE-Proton*-x86-64-v3.tar.gz` 到 `~/.steam/steam/compatibilitytools.d/` 并重启 Steam。
