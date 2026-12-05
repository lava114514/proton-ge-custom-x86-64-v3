# Settings here will take effect for all games run with this Proton-GE (x86-64-v3) build.
# Reference: proton-ge-custom-bin user_settings.py

user_settings = {
    # Enable Wayland display output (required for HDR support)
    # "PROTON_ENABLE_WAYLAND": "1",
    # Enable HDR support (requires PROTON_ENABLE_WAYLAND=1)
    # "PROTON_ENABLE_HDR": "1",

    # Enable AMD FSR4 upgrade
    # "PROTON_FSR4_UPGRADE": "1",

    # Disable AMD FSR (enabled by default in Proton-GE)
    # "WINE_FULLSCREEN_FSR": "0",
    # "WINE_FULLSCREEN_FSR_MODE": "quality",
    # "WINE_FULLSCREEN_FSR_STRENGTH": "2",

    # Convenience method for dumping a debug log to $PROTON_LOG_DIR/steam-$APPID.log
    # "PROTON_LOG": "1",

    # Disable DX12 / Force winegstreamer instead of winedmo
    # "PROTON_NO_D3D12": "1",
    # "PROTON_MEDIA_USE_GST": "1",

    # DXVK HUD & frame rate limit
    # "DXVK_HUD": "devinfo,fps",
    # "DXVK_FRAME_RATE": "0",
}
