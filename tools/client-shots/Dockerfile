# Klient UT2004 (OldUnreal 3374, Linux amd64) bez monitoru: Xvfb + Mesa llvmpipe, xdotool pro klávesy, screenshoty přes ImageMagick.
FROM debian:13
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb mesa-utils xdotool imagemagick x11-utils libgl1 libopengl0 libgl1-mesa-dri libglx-mesa0 libegl1 \
      libpulse0 libasound2t64 libxcursor1 libxrandr2 libxi6 libxss1 libxkbcommon0 libwayland-client0 libdecor-0-0 libxext6 \
      ca-certificates procps && rm -rf /var/lib/apt/lists/*
ENV SDL_VIDEO_FORCE_EGL=1 LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe SDL_AUDIODRIVER=dummy
WORKDIR /ut/System
