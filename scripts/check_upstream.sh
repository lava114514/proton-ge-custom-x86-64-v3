#!/usr/bin/env bash
set -euo pipefail

UPSTREAM_REPO="${UPSTREAM_REPO:-GloriousEggroll/proton-ge-custom}"
TARGET_REPO="${GITHUB_REPOSITORY:-}"
REQUESTED_TAG="${1:-}"
FORCE_BUILD="${2:-false}"

if [[ -n "$REQUESTED_TAG" ]]; then
  UPSTREAM_TAG="$REQUESTED_TAG"
else
  UPSTREAM_TAG="$(curl -fsSL \
    ${GITHUB_TOKEN:+-H "Authorization: Bearer ${GITHUB_TOKEN}"} \
    -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/${UPSTREAM_REPO}/releases/latest" \
    | jq -r '.tag_name')"
fi

if [[ -z "$UPSTREAM_TAG" || "$UPSTREAM_TAG" == "null" ]]; then
  echo "ERROR: 无法获取上游 ${UPSTREAM_REPO} 最新版本标签" >&2
  exit 1
fi

RELEASE_TAG="${UPSTREAM_TAG}-x86-64-v3"
# 将 GE-Proton11-14 转换为 Arch PKGBUILD 合法的 pkgver (如 11.14)
PKGVER="${UPSTREAM_TAG#GE-Proton}"
PKGVER="${PKGVER//-/.}"

SHOULD_BUILD="true"
if [[ "$FORCE_BUILD" != "true" && -n "$TARGET_REPO" ]]; then
  HTTP_CODE="$(curl -sS -o /dev/null -w "%{http_code}" \
    ${GITHUB_TOKEN:+-H "Authorization: Bearer ${GITHUB_TOKEN}"} \
    -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/${TARGET_REPO}/releases/tags/${RELEASE_TAG}")"
  if [[ "$HTTP_CODE" == "200" ]]; then
    echo "Release ${RELEASE_TAG} 已存在，跳过重复编译。"
    SHOULD_BUILD="false"
  fi
fi

echo "upstream_tag=${UPSTREAM_TAG}"
echo "release_tag=${RELEASE_TAG}"
echo "pkgver=${PKGVER}"
echo "should_build=${SHOULD_BUILD}"

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  {
    echo "upstream_tag=${UPSTREAM_TAG}"
    echo "release_tag=${RELEASE_TAG}"
    echo "pkgver=${PKGVER}"
    echo "should_build=${SHOULD_BUILD}"
  } >> "$GITHUB_OUTPUT"
fi
