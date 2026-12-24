# checkout - the demo app that breaks, in the namespace sre-demo.
#   docker build -t localhost/checkout:1.0 demo-app
#
# There is no checkout:1.1. break.sh bad-image asks for it, and the pull fails.

FROM docker.io/library/python:3.12-slim

COPY app.py /app/app.py
RUN useradd --uid 10001 --no-create-home checkout
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "/app/app.py"]
