FROM python:3.11-alpine3.20

RUN addgroup -g 2000 app \
 && adduser -u 1000 -G app -D -s /bin/nologin app

 ENV PROJECT_LOCATION="/app" \
    PATH="/app/.venv/bin:$PATH"

WORKDIR $PROJECT_LOCATION

RUN apk add --no-cache --repository=https://dl-cdn.alpinelinux.org/alpine/edge/community \
    bash \
    librdkafka \
    librdkafka-dev \
    postgresql-libs

RUN apk add --no-cache --virtual .build-deps gcc musl-dev postgresql-dev git

COPY migrations/ /app/migrations/

COPY src/ pyproject.toml uv.lock README.md entrypoint.sh $PROJECT_LOCATION/

RUN ls /app/migrations

RUN pip install --no-cache-dir --upgrade \
    invoke uv \
    "wheel>=0.38.0" \
    "setuptools>=65.5.1"

RUN --mount=type=secret,id=netrc,dst=/root/.netrc \
    uv sync --frozen

RUN uv cache clean && \
    pip uninstall uv -y && \
    apk del .build-deps && \
    rm -rf \
      /root/ \
      /tmp/* \
      /var/cache/apk/* \
      .netrc .ssh .github .git .aws .azure

COPY entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/entrypoint.sh

USER app

