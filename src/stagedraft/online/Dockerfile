# Build using only the online package as context. No project files are copied.
FROM python:3.12-slim
RUN python -m pip install --no-cache-dir --only-binary=:all: numpy==2.2.6 Pillow==11.2.1 opencv-python-headless==4.11.0.86
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OPENCV_OPENCL_RUNTIME=disabled OPENCV_LOG_LEVEL=OFF
WORKDIR /tmp
USER 65534:65534
ENTRYPOINT ["python", "-I", "-B", "-u", "-X", "utf8", "-c"]
