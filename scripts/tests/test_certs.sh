#!/usr/bin/env bash
#
# test_certs.sh - test scripts/certs.sh without Docker or network access.
#
# Runs a copy of certs.sh in a temporary project with a fake forge.sh that
# records every call and can be told to fail.

set -euo pipefail

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

settings() {
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    TEST_ROOT="$(mktemp -d)"
    CERTS_SCRIPT="${TEST_ROOT}/scripts/certs.sh"
    CALLS_FILE="${TEST_ROOT}/calls"
    LOG_FILE="${TEST_ROOT}/logs/certs.log"
    CERT_STATE_FILE="${TEST_ROOT}/certificate-state"

    # The fake forge.sh appends its arguments here.
    export CALLS_FILE CERT_STATE_FILE
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logger() {
    local level="${1}"
    local message="${2}"

    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [${level}] ${message}" >&2
}

error() {
    logger "ERROR" "${1}"
    return 1
}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

setup() {
    mkdir -p "${TEST_ROOT}/scripts" "${TEST_ROOT}/env/prod" "${TEST_ROOT}/logs"
    cp "${PROJECT_ROOT}/scripts/certs.sh" "${CERTS_SCRIPT}"
    touch "${TEST_ROOT}/.env" "${CALLS_FILE}"

    cat > "${TEST_ROOT}/.env.local" <<'ENV'
export APP_ENV="${TEST_APP_ENV:-prod}"
ENV

    cat > "${TEST_ROOT}/env/prod/.env" <<'ENV'
export DOMAIN="example.test"
export CERTBOT_EMAIL="${TEST_EMAIL:-}"
export CERTBOT_STAGING="${CERTBOT_STAGING:-false}"
ENV

    cat > "${TEST_ROOT}/forge.sh" <<'FORGE'
#!/usr/bin/env bash
echo "$*" >> "${CALLS_FILE}"

if [[ -n "${TEST_EXPECT_CWD:-}" && "${PWD}" != "${TEST_EXPECT_CWD}" ]]; then
    exit 1
fi

if [[ -n "${TEST_FAIL:-}" && "$*" == *"${TEST_FAIL}"* ]]; then
    exit 1
fi

if [[ "$*" == *"ensure-certificate-volumes"* || "$*" == *" up -d --wait"* ]]; then
    exit 0
fi

if [[ "$*" == *"test -f /etc/letsencrypt/renewal/"* ]]; then
    [[ "$(cat "${CERT_STATE_FILE}")" == "managed" ]]
    exit
fi

if [[ "$*" == *"openssl x509 -checkend"* ]]; then
    [[ "${TEST_EXPIRING:-false}" == "false" ]]
    exit
fi

if [[ "$*" == *"openssl req"* ]]; then
    echo dummy > "${CERT_STATE_FILE}"
fi

if [[ "$*" == *"rm -rf /etc/letsencrypt/live/"* ]]; then
    echo none > "${CERT_STATE_FILE}"
fi

if [[ "$*" == *"certbot certonly"* ]]; then
    echo managed > "${CERT_STATE_FILE}"
fi

if [[ "$*" == *"certbot certificates"* ]]; then
    if [[ "${TEST_NO_CERT:-false}" == "true" ]]; then
        echo "No certificates found."
    else
        echo "  Certificate Name: example.test"
    fi
fi
FORGE

    chmod +x "${TEST_ROOT}/forge.sh"
}

cleanup() {
    rm -rf -- "${TEST_ROOT}"
}

# ---------------------------------------------------------------------------
# Assertions
# ---------------------------------------------------------------------------

run_certs() {
    local expected="${1}"
    local status=0
    shift

    printf '' > "${CALLS_FILE}"
    echo "${TEST_INITIAL_STATE:-managed}" > "${CERT_STATE_FILE}"
    "${CERTS_SCRIPT}" "$@" &> /dev/null || status=$?

    [[ "${status}" -eq "${expected}" ]] || error "certs.sh $* exited ${status}, expected ${expected}"
}

assert_called() {
    grep -Fq -- "${1}" "${CALLS_FILE}" || error "Expected forge.sh call: ${1}"
}

assert_not_called() {
    ! grep -Fq -- "${1}" "${CALLS_FILE}" || error "Unexpected forge.sh call: ${1}"
}

assert_state() {
    [[ "$(cat "${CERT_STATE_FILE}")" == "${1}" ]] || error "Expected certificate state: ${1}"
}

assert_logged() {
    grep -Fq -- "${1}" "${LOG_FILE}" || error "Expected log entry: ${1}"
}

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

test_arguments() {
    run_certs 0 help
    run_certs 2 invalid
    run_certs 2 issue renew
}

test_environment() {
    TEST_APP_ENV=dev run_certs 3 renew
    assert_not_called "certbot"
    assert_logged "[ERROR] Certificates can only be managed in production"

    TEST_APP_ENV=dev run_certs 3 bootstrap
    assert_not_called "ensure-certificate-volumes"

    CERTBOT_STAGING=invalid run_certs 3 issue
    assert_not_called "certbot"
}

test_issue() {
    run_certs 0 issue
    assert_called "--register-unsafely-without-email"
    assert_not_called "--staging"
    assert_called "exec -T nginx nginx -t"
    assert_called "exec -T nginx nginx -s reload"
    assert_logged "[INFO] Running issue for example.test"
    assert_logged "[INFO] Completed issue for example.test"

    TEST_EMAIL="test@example.test" CERTBOT_STAGING=true run_certs 0 issue
    assert_called "--email test@example.test --staging"
    assert_not_called "--register-unsafely-without-email"

    CERTBOT_STAGING=true run_certs 0 issue
    assert_called "--staging"

    TEST_FAIL="certbot certonly" run_certs 5 issue
    assert_not_called "exec -T nginx"
}

test_renew() {
    run_certs 0 renew
    assert_called "certbot renew --cert-name example.test --quiet"
    assert_called "exec -T nginx nginx -s reload"

    TEST_FAIL="certbot renew" run_certs 5 renew
    assert_not_called "exec -T nginx"
}

test_nginx_check() {
    TEST_FAIL="nginx nginx -t" run_certs 5 renew
    assert_not_called "nginx -s reload"
}

test_status() {
    run_certs 0 status
    TEST_NO_CERT=true run_certs 5 status
    TEST_FAIL="certbot certificates" run_certs 5 status
}

test_bootstrap() {
    TEST_INITIAL_STATE=none run_certs 0 bootstrap
    assert_called "ensure-certificate-volumes"
    assert_called "openssl req"
    assert_called "up -d --wait"
    assert_called "rm -rf /etc/letsencrypt/live/example.test"
    assert_called "certbot certonly"
    assert_called "nginx -s reload"
    assert_state "managed"

    TEST_INITIAL_STATE=managed run_certs 0 bootstrap
    assert_called "certbot certificates --cert-name example.test"
    assert_not_called "openssl req"
    assert_not_called "up -d --wait"

    TEST_INITIAL_STATE=none TEST_FAIL="ensure-certificate-volumes" run_certs 5 bootstrap
    assert_not_called "openssl req"

    TEST_INITIAL_STATE=none TEST_FAIL="up -d --wait" run_certs 5 bootstrap
    assert_not_called "certbot certonly"
    assert_state "dummy"

    TEST_INITIAL_STATE=none TEST_FAIL="certbot certonly" run_certs 5 bootstrap
    assert_state "dummy"

    TEST_INITIAL_STATE=none TEST_FAIL="nginx nginx -t" run_certs 5 bootstrap
    assert_state "managed"
}

test_check() {
    run_certs 0 check
    assert_called "openssl x509 -checkend 1209600 -noout -in /etc/letsencrypt/live/example.test/fullchain.pem"
    assert_logged "[INFO] Completed check for example.test"

    TEST_EXPIRING=true run_certs 6 check
    assert_logged "[ERROR] Certificate is missing or expires within 14 days"
}

test_working_directory() {
    (cd / && TEST_EXPECT_CWD="${TEST_ROOT}" run_certs 0 status)
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
    settings
    trap cleanup EXIT
    setup

    test_arguments
    test_environment
    test_issue
    test_renew
    test_nginx_check
    test_status
    test_bootstrap
    test_check
    test_working_directory

    logger "INFO" "Certificate script tests passed"
}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

main "$@"
