ARG BASE
FROM ${BASE}
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-liberation fonts-noto-color-emoji \
    fonts-inter-variable fonts-manrope fonts-karla fonts-ebgaramond fonts-vollkorn \
    fonts-league-spartan fonts-bebas-neue fonts-jetbrains-mono \
 && rm -rf /var/lib/apt/lists/* \
 && echo 'export CHROMIUM_FLAGS="$CHROMIUM_FLAGS --no-sandbox --disable-dev-shm-usage"' \
    > /etc/chromium.d/in-a-container
COPY fonts.css /opt/pages/fonts/
# Keep only the listed files, so that a page looks the same here and when it is opened live.
RUN cd /usr/share/fonts \
 && find . -type f -path '*/*/*' ! -path '*liberation*' ! -path '*dejavu*' ! -path '*noto*' \
    | while read -r file; do \
        if grep -qF "\"$(basename "$file")\"" /opt/pages/fonts/fonts.css; \
        then cp "$file" /opt/pages/fonts/; else rm "$file"; fi; \
      done \
 && fc-cache -f
COPY browser.mjs screenshot.mjs /opt/pages/
RUN chmod 755 /opt/pages/screenshot.mjs && ln -s /opt/pages/screenshot.mjs /usr/local/bin/screenshot
# Another user checks the finished pages. The agent cannot read how that is done.
COPY look.mjs /opt/look/
RUN useradd --uid 1001 --create-home looker \
 && npm install --prefix /opt/look --no-save --ignore-scripts --no-fund --no-audit axe-core@4.14.1 \
 && chown -R looker /opt/look && chmod 700 /opt/look
ENV CHROME_PATH=/usr/bin/chromium PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
USER node
