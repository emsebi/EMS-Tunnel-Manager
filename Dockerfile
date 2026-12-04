FROM ghcr.io/xtls/xray-core:26.11.9 AS xray-core
FROM debian:bookworm-slim
COPY --from=xray-core /usr/local/bin/xray /usr/local/bin/xray
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-flask wireguard-tools iproute2 iputils-ping iperf3 qrencode ca-certificates curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY tunnelctl.py diagnostics.py webapp.py multipath.py multipath_web.py policyctl.py proxy_profiles.py proxy_web.py ingress_routes.py ingress_web.py wg_inbounds.py wg_inbounds_web.py paqet_clients.py paqet_web.py xray_runtime.py xray_web.py topology_web.py simple_web.py connection_model.py transport_configs.py /app/
COPY static /app/static
ENV PYTHONUNBUFFERED=1 EMS_DATA=/data
EXPOSE 8080/tcp 51820-51840/udp
CMD ["python3","webapp.py"]
