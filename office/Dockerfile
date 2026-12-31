# The Word editor in the app: Collabora Online with the fonts of the DTPs, the same as in
# backend/Dockerfile, so that a page in the editor is a page of the PDF.
FROM debian:trixie-slim AS fonts
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-urw-base35 fonts-lohit-deva \
    && rm -rf /var/lib/apt/lists/*

# CODE, the free edition: its maker advises a paid edition (the same program) for real use.
FROM collabora/code@sha256:4bd55e0ce1d019bd491c661136c69eac51d8e2d0b273ce3d3da33f54f2fc798d
COPY --from=fonts /usr/share/fonts/opentype/urw-base35/P052-*.otf \
    /usr/share/fonts/truetype/lohit-devanagari/ /opt/collaboraoffice/share/fonts/truetype/
COPY 60-dtp-fonts.conf /etc/fonts/conf.d/
COPY 60-dtp-fonts.conf /opt/cool/systemplate/etc/fonts/conf.d/
