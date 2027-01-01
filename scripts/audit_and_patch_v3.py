#!/usr/bin/env python3
"""
Audit and patch GloriousEggroll/proton-ge-custom build files for x86-64-v3.

Scans Makefile, Makefile.in, configure.sh, and make/rules-*.mk:
1. Patches x86_64_CFLAGS (-march=nocona -> -march=x86-64-v3) in Makefile.in.
2. Optionally adjusts optimization level (-O2 / -O3) in Makefile.in.
3. Injects Rust -C target-cpu=x86-64-v3 for x86_64 targets in make/rules-cargo.mk.
4. Audits all remaining make/rules-*.mk and configure.sh files for any other
   hardcoded x86_64 -march= flags, while explicitly preserving i386_CFLAGS
   (32-bit x86 does not support -march=x86-64-v3 and Win32 PE 4-byte stack
   alignment breaks under AVX/AVX2) and ARM64 flags.
5. Outputs a Markdown audit report and a unified diff patch.
"""

from __future__ import annotations

import argparse
import difflib
import pathlib
import re
import sys
from dataclasses import dataclass, field


@dataclass
class ChangeRecord:
    file: str
    line_no: int
    before: str
    after: str
    reason: str


@dataclass
class SkipRecord:
    file: str
    line_no: int
    content: str
    reason: str


@dataclass
class AuditReport:
    scanned_files: list[str] = field(default_factory=list)
    changes: list[ChangeRecord] = field(default_factory=list)
    skips: list[SkipRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def discover_build_files(src_dir: pathlib.Path) -> list[pathlib.Path]:
    """Collect all Proton build-system files to inspect."""
    candidates: list[pathlib.Path] = []
    for name in ("Makefile", "Makefile.in", "configure.sh"):
        p = src_dir / name
        if p.is_file():
            candidates.append(p)

    make_dir = src_dir / "make"
    if make_dir.is_dir():
        candidates.extend(sorted(make_dir.glob("*.mk")))

    return candidates


def patch_makefile_in(
    path: pathlib.Path,
    rel: str,
    opt_level: str,
    strip_debug_info: bool,
    report: AuditReport,
) -> tuple[str, str]:
    """Patch Makefile.in for x86-64-v3 while keeping i386 and ARM64 safe."""
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    new_lines: list[str] = []

    patched_x86_64_cflags = False
    x86_64_var_re = re.compile(r"^(\s*x86_64_CFLAGS\s*[:+?]?=)(.*)$")
    i386_var_re = re.compile(r"^(\s*i386_CFLAGS\s*[:+?]?=)(.*)$")
    arm_var_re = re.compile(r"^(\s*(?:aarch64|arm64ec)_CFLAGS\s*[:+?]?=)(.*)$")
    global_cflags_re = re.compile(r"^(\s*CFLAGS\s*=\s*)(-O[0-3s])(\b.*)$")
    ggdb_re = re.compile(r"(^|\s)-ggdb\b")
    generic_march_re = re.compile(r"-march=(nocona|x86-64)\b")

    for idx, line in enumerate(lines, start=1):
        stripped = line.rstrip("\r\n")
        eol = line[len(stripped):]

        if x86_64_var_re.match(stripped):
            if generic_march_re.search(stripped):
                updated = generic_march_re.sub("-march=x86-64-v3", stripped)
                patched_x86_64_cflags = True
                report.changes.append(
                    ChangeRecord(
                        file=rel,
                        line_no=idx,
                        before=stripped,
                        after=updated,
                        reason="升级 64 位全局编译架构基准从 nocona/x86-64 到 x86-64-v3（涵盖 Unix 与 Windows x86_64 组件）",
                    )
                )
                new_lines.append(updated + eol)
                continue
            elif "-march=x86-64-v3" in stripped:
                patched_x86_64_cflags = True
                report.skips.append(
                    SkipRecord(
                        file=rel,
                        line_no=idx,
                        content=stripped,
                        reason="已包含 -march=x86-64-v3，无需重复修改",
                    )
                )
                new_lines.append(line)
                continue
            else:
                updated = f"{stripped} -march=x86-64-v3"
                patched_x86_64_cflags = True
                report.changes.append(
                    ChangeRecord(
                        file=rel,
                        line_no=idx,
                        before=stripped,
                        after=updated,
                        reason="为 x86_64_CFLAGS 追加 -march=x86-64-v3",
                    )
                )
                new_lines.append(updated + eol)
                continue

        if i386_var_re.match(stripped):
            report.skips.append(
                SkipRecord(
                    file=rel,
                    line_no=idx,
                    content=stripped,
                    reason=(
                        "刻意保留 32 位标志不变：GCC/Clang 不支持对 i386/i686 使用 -march=x86-64-v3，"
                        "且 Win32 PE 仅保证 4 字节栈对齐，启用 AVX/AVX2 会导致 32 位游戏/DXVK 崩溃"
                    ),
                )
            )
            new_lines.append(line)
            continue

        if arm_var_re.match(stripped):
            report.skips.append(
                SkipRecord(
                    file=rel,
                    line_no=idx,
                    content=stripped,
                    reason="ARM64/ARM64EC 架构标志，与 x86-64-v3 无关",
                )
            )
            new_lines.append(line)
            continue

        m_opt = global_cflags_re.match(stripped)
        if m_opt and opt_level != "O2":
            target_flag = f"-{opt_level}"
            if m_opt.group(2) != target_flag:
                updated = f"{m_opt.group(1)}{target_flag}{m_opt.group(3)}"
                report.changes.append(
                    ChangeRecord(
                        file=rel,
                        line_no=idx,
                        before=stripped,
                        after=updated,
                        reason=f"按 CI 参数将全局优化等级调整为 {target_flag}",
                    )
                )
                new_lines.append(updated + eol)
                continue

        if strip_debug_info and ggdb_re.search(stripped) and not stripped.lstrip().startswith("#"):
            updated = ggdb_re.sub(r"\1-g0", stripped)
            report.changes.append(
                ChangeRecord(
                    file=rel,
                    line_no=idx,
                    before=stripped,
                    after=updated,
                    reason="将 -ggdb 替换为 -g0 以大幅减少编译中间产物与 ccache 磁盘占用（make redist 默认会 strip 调试符号）",
                )
            )
            new_lines.append(updated + eol)
            continue

        # Check any other stray -march=nocona on non-i386 lines
        if generic_march_re.search(stripped) and "i386" not in stripped.lower():
            updated = generic_march_re.sub("-march=x86-64-v3", stripped)
            report.changes.append(
                ChangeRecord(
                    file=rel,
                    line_no=idx,
                    before=stripped,
                    after=updated,
                    reason="将组件级非 i386 的 -march=nocona/x86-64 统一替换为 -march=x86-64-v3",
                )
            )
            new_lines.append(updated + eol)
            continue

        new_lines.append(line)

    if not patched_x86_64_cflags:
        raise RuntimeError(
            f"ERROR: 未在 {rel} 中找到 x86_64_CFLAGS 定义！上游构建系统可能已重构，请人工检查。"
        )

    return original, "".join(new_lines)


def patch_rules_cargo(
    path: pathlib.Path,
    rel: str,
    report: AuditReport,
) -> tuple[str, str]:
    """Ensure x86_64 Rust targets compiled via Cargo use -C target-cpu=x86-64-v3."""
    original = path.read_text(encoding="utf-8")

    if "target-cpu=x86-64-v3" in original:
        report.skips.append(
            SkipRecord(
                file=rel,
                line_no=1,
                content="(file-level)",
                reason="已包含 target-cpu=x86-64-v3，无需重复注入",
            )
        )
        return original, original

    # Inject target-specific Cargo env vars at the top of rules-cargo.mk so both
    # x86_64-unknown-linux-gnu and x86_64-pc-windows-gnu automatically get
    # -C target-cpu=x86-64-v3 without affecting i686 or aarch64 Rust targets.
    injection = (
        "# Added by proton-ge-custom-x86-64-v3 CI: enable x86-64-v3 for 64-bit Rust targets only\n"
        "export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUSTFLAGS += -C target-cpu=x86-64-v3\n"
        "export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUSTFLAGS += -C target-cpu=x86-64-v3\n"
        "\n"
    )
    updated = injection + original
    report.changes.append(
        ChangeRecord(
            file=rel,
            line_no=1,
            before="(top of make/rules-cargo.mk)",
            after="export CARGO_TARGET_X86_64_{UNKNOWN_LINUX_GNU,PC_WINDOWS_GNU}_RUSTFLAGS += -C target-cpu=x86-64-v3",
            reason="Rust/Cargo 不读取 x86_64_CFLAGS，需通过目标架构专用环境变量为 x86_64 Rust 组件启用 x86-64-v3（不影响 i686/aarch64）",
        )
    )
    return original, updated


def audit_and_patch_generic_file(
    path: pathlib.Path,
    rel: str,
    report: AuditReport,
) -> tuple[str, str]:
    """Audit other make/rules-*.mk, Makefile, and configure.sh for hardcoded arch flags."""
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    new_lines: list[str] = []

    generic_march_re = re.compile(r"-march=(nocona|x86-64)\b")
    arch_mention_re = re.compile(r"(x86_64_CFLAGS|i386_CFLAGS|-march=|-mtune=|target-cpu)")

    for idx, line in enumerate(lines, start=1):
        stripped = line.rstrip("\r\n")
        eol = line[len(stripped):]

        if generic_march_re.search(stripped):
            if "i386" in stripped.lower() or "i686" in stripped.lower():
                report.skips.append(
                    SkipRecord(
                        file=rel,
                        line_no=idx,
                        content=stripped,
                        reason="32 位目标架构行，保留原有 -march 以避免编译失败或栈对齐崩溃",
                    )
                )
                new_lines.append(line)
            else:
                updated = generic_march_re.sub("-march=x86-64-v3", stripped)
                report.changes.append(
                    ChangeRecord(
                        file=rel,
                        line_no=idx,
                        before=stripped,
                        after=updated,
                        reason="替换构建规则中硬编码的 x86_64 架构标志为 x86-64-v3",
                    )
                )
                new_lines.append(updated + eol)
            continue

        if arch_mention_re.search(stripped) and not stripped.lstrip().startswith("#"):
            report.skips.append(
                SkipRecord(
                    file=rel,
                    line_no=idx,
                    content=stripped,
                    reason="已通过变量自动继承 Makefile.in 中的架构标志（无需硬编码修改）",
                )
            )

        new_lines.append(line)

    return original, "".join(new_lines)


def render_report(report: AuditReport, opt_level: str) -> str:
    """Format the audit findings as a Markdown report."""
    out: list[str] = [
        "# x86-64-v3 构建文件检查与修改报告",
        "",
        f"- **优化等级**: `-{opt_level}`",
        f"- **已扫描文件数**: {len(report.scanned_files)}",
        f"- **已修改处数**: {len(report.changes)}",
        f"- **显式跳过/继承核验处数**: {len(report.skips)}",
        "",
        "## 1. 已扫描的编译相关文件",
        "",
    ]
    for f in report.scanned_files:
        out.append(f"- `{f}`")

    out.extend(["", "## 2. 已应用的 x86-64-v3 修改", ""])
    if not report.changes:
        out.append("_无修改_")
    else:
        for ch in report.changes:
            out.append(f"### `{ch.file}` (第 {ch.line_no} 行)")
            out.append(f"- **原因**: {ch.reason}")
            out.append(f"- **修改前**: `{ch.before}`")
            out.append(f"- **修改后**: `{ch.after}`")
            out.append("")

    out.extend(["## 3. 核验通过 / 刻意保留项", ""])
    if not report.skips:
        out.append("_无_")
    else:
        for sk in report.skips:
            out.append(f"- `{sk.file}:{sk.line_no}` — `{sk.content}`")
            out.append(f"  - 说明：{sk.reason}")

    if report.warnings:
        out.extend(["", "## 4. 警告", ""])
        for w in report.warnings:
            out.append(f"- {w}")

    out.append("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit and patch proton-ge-custom build files for x86-64-v3."
    )
    parser.add_argument(
        "--src",
        type=pathlib.Path,
        required=True,
        help="Path to cloned proton-ge-custom repository",
    )
    parser.add_argument(
        "--opt-level",
        choices=("O2", "O3"),
        default="O2",
        help="Global C/C++ optimization level (default: O2)",
    )
    parser.add_argument(
        "--report",
        type=pathlib.Path,
        default=None,
        help="Optional path to write Markdown audit report",
    )
    parser.add_argument(
        "--diff",
        type=pathlib.Path,
        default=None,
        help="Optional path to write unified diff of all modifications",
    )
    parser.add_argument(
        "--strip-debug-info",
        action="store_true",
        help="Replace -ggdb with -g0 in Makefile.in to save CI disk space and ccache size",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect and generate report/diff without modifying files on disk",
    )
    args = parser.parse_args()

    src_dir = args.src.resolve()
    if not src_dir.is_dir():
        print(f"ERROR: source directory not found: {src_dir}", file=sys.stderr)
        return 1

    build_files = discover_build_files(src_dir)
    if not build_files:
        print(f"ERROR: no Proton build files found under {src_dir}", file=sys.stderr)
        return 1

    report = AuditReport()
    all_diffs: list[str] = []

    for file_path in build_files:
        rel = file_path.relative_to(src_dir).as_posix()
        report.scanned_files.append(rel)

        if rel == "Makefile.in":
            original, updated = patch_makefile_in(
                file_path, rel, args.opt_level, args.strip_debug_info, report
            )
        elif rel == "make/rules-cargo.mk":
            original, updated = patch_rules_cargo(file_path, rel, report)
        else:
            original, updated = audit_and_patch_generic_file(file_path, rel, report)

        if updated != original:
            diff_lines = list(
                difflib.unified_diff(
                    original.splitlines(keepends=True),
                    updated.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                )
            )
            all_diffs.extend(diff_lines)
            if not args.dry_run:
                file_path.write_text(updated, encoding="utf-8")

    md_report = render_report(report, args.opt_level)
    print(md_report)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md_report, encoding="utf-8")

    if args.diff:
        args.diff.parent.mkdir(parents=True, exist_ok=True)
        args.diff.write_text("".join(all_diffs), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
