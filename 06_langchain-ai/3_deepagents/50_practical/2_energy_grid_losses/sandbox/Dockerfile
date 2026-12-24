# The sandbox: where the MODEL'S code runs. Python, pandas, matplotlib and gridlib.py.
#   docker build -t localhost/grid-sandbox:1.0 sandbox
#
# No agent, no key and no network inside (k8s/sandbox-policy.yaml, `--network none`
# on the laptop). The agent sends commands in with `exec` and reads files out.

FROM docker.io/library/python:3.12-slim

RUN pip install --no-cache-dir pandas==2.3.3 matplotlib==3.10.7

# tested building blocks for the model's scripts: `import gridlib` (read-only, like all of /)
COPY gridlib.py /opt/grid/gridlib.py

RUN useradd --uid 10001 --create-home analyst
USER 10001
WORKDIR /workspace
# matplotlib writes a font cache - into /tmp, because the root filesystem is read-only
ENV MPLCONFIGDIR=/tmp/matplotlib MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/grid

# the pod waits for commands. activeDeadlineSeconds ends it anyway after 30 minutes.
CMD ["sleep", "1800"]
