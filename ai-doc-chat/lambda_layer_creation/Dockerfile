FROM public.ecr.aws/lambda/python:3.12

RUN mkdir -p /opt/python

COPY requirements.txt .

RUN dnf install -y zip

RUN pip install -r requirements.txt -t /opt/python/

RUN cd /opt && zip -r /lambda-layer.zip python
