#!/bin/bash

IMAGE_NAME="lambda-layer-image"
CONTAINER_NAME="lambda-layer-container"
ZIP_FILE="lambda-layer.zip"

docker build --platform linux/amd64 -t $IMAGE_NAME .

docker create --name $CONTAINER_NAME $IMAGE_NAME

docker cp $CONTAINER_NAME:/lambda-layer.zip ./$ZIP_FILE

# Delete docker container
docker rm $CONTAINER_NAME

# Delete Docker image
docker rmi $IMAGE_NAME
