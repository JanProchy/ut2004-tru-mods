# Bench client: ut2004-client-shots (tools/client-shots) + iproute2 for tc netem (extra latency/jitter/loss)
FROM ut2004-client-shots
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 && rm -rf /var/lib/apt/lists/*
