#!/usr/bin/env bash
#
# test_forge_volumes.sh - test production certificate volume setup.

set -euo pipefail

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

settings() {
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    TEST_ROOT="$(mktemp -d)"
    FORGE_SCRIPT="${TEST_ROOT}/forge.sh"
    DOCKER_CALLS="${TEST_ROOT}/docker-calls"
    export DOCKER_CALLS
}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

setup() {
    mkdir -p "${TEST_ROOT}/bin" "${TEST_ROOT}/env/prod" "${TEST_ROOT}/env/dev"
    cp "${PROJECT_ROOT}/forge.sh" "${FORGE_SCRIPT}"
    chmod +x "${FORGE_SCRIPT}"

    cat > "${TEST_ROOT}/.env.local.example" <<'ENV'
export APP_ENV='prod'
export DJANGO_SECRET_KEY='test'
export POSTGRES_PASSWORD='test'
ENV
    cat > "${TEST_ROOT}/.env.local" <<'ENV'
export APP_ENV="${TEST_APP_ENV:-prod}"
export DJANGO_SECRET_KEY='test'
export POSTGRES_PASSWORD='test'
ENV
    cat > "${TEST_ROOT}/env/prod/.env" <<'ENV'
export COMPOSE_PROJECT_NAME='budgie-prod'
export LETSENCRYPT_VOLUME_NAME='test_letsencrypt'
export ACME_VOLUME_NAME='test_acme'
ENV
    cat > "${TEST_ROOT}/env/dev/.env" <<'ENV'
export COMPOSE_PROJECT_NAME='budgie-dev'
ENV
    touch "${TEST_ROOT}/.env" "${DOCKER_CALLS}"

    cat > "${TEST_ROOT}/bin/docker" <<'DOCKER'
#!/usr/bin/env bash
if [[ "$*" == "info" ]]; then
    exit 0
fi

echo "$*" >> "${DOCKER_CALLS}"
DOCKER
    chmod +x "${TEST_ROOT}/bin/docker"
}

cleanup() {
    rm -rf -- "${TEST_ROOT}"
}

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

test_production_volumes() {
    (cd "${TEST_ROOT}" && PATH="${TEST_ROOT}/bin:${PATH}" ./forge.sh ensure-certificate-volumes)

    grep -Fxq 'volume create --name test_letsencrypt' "${DOCKER_CALLS}"
    grep -Fxq 'volume create --name test_acme' "${DOCKER_CALLS}"
    [[ "$(wc -l < "${DOCKER_CALLS}")" -eq 2 ]]
}

test_development_refused() {
    local status=0

    (cd "${TEST_ROOT}" && TEST_APP_ENV=dev PATH="${TEST_ROOT}/bin:${PATH}" \
        ./forge.sh ensure-certificate-volumes) >/dev/null 2>&1 || status=$?

    [[ "${status}" -eq 6 ]]
    [[ "$(wc -l < "${DOCKER_CALLS}")" -eq 2 ]]
}

test_invalid_arguments() {
    local status=0

    (cd "${TEST_ROOT}" && PATH="${TEST_ROOT}/bin:${PATH}" \
        ./forge.sh ensure-certificate-volumes extra) >/dev/null 2>&1 || status=$?

    [[ "${status}" -eq 2 ]]
    [[ "$(wc -l < "${DOCKER_CALLS}")" -eq 2 ]]
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
    settings
    trap cleanup EXIT
    setup

    test_production_volumes
    test_development_refused
    test_invalid_arguments

    echo "Forge certificate volume tests passed."
}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

main "$@"
