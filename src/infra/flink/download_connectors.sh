#!/usr/bin/env bash
# Download Flink connector JARs required for Kafka + Avro integration.
# These must match the Flink version in docker-compose.yml (2.2.0).
#
# Usage: ./download_connectors.sh
# JARs are saved to the same directory as this script.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
JAR_DIR="${SCRIPT_DIR}/jars"
mkdir -p "${JAR_DIR}"

MAVEN_CENTRAL="https://repo1.maven.org/maven2"

# Flink SQL Kafka connector (uber-jar for Flink 2.x)
KAFKA_CONNECTOR="flink-sql-connector-kafka-4.0.1-2.0.jar"
KAFKA_URL="${MAVEN_CENTRAL}/org/apache/flink/flink-sql-connector-kafka/4.0.1-2.0/${KAFKA_CONNECTOR}"

# Flink SQL Avro format (must match Flink version)
AVRO_FORMAT="flink-sql-avro-2.2.0.jar"
AVRO_URL="${MAVEN_CENTRAL}/org/apache/flink/flink-sql-avro/2.2.0/${AVRO_FORMAT}"

for url in "${KAFKA_URL}" "${AVRO_URL}"; do
    filename="$(basename "${url}")"
    dest="${JAR_DIR}/${filename}"
    if [ -f "${dest}" ]; then
        echo "Already exists: ${dest}"
    else
        echo "Downloading ${filename} ..."
        curl -fSL -o "${dest}" "${url}"
        echo "Saved to ${dest}"
    fi
done

echo ""
echo "Done. JARs in ${JAR_DIR}:"
ls -lh "${JAR_DIR}"/*.jar
