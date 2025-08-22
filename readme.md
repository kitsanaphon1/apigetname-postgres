# 1. build image
docker build -t insurance-api:latest .

# 2. login docker hub
docker login

# 3. tag
docker tag insurance-api:latest sooyaa02/insurance-api:1.0.0
docker tag insurance-api:latest sooyaa02/insurance-api:latest

# 4. push
docker push sooyaa02/insurance-api:1.0.0

