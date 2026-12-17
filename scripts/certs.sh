#!/usr/bin/env bash
#
# certs.sh - manage the Budgie production certificate.
#
# Loads the production env layers, runs Certbot through forge.sh, and reloads
# nginx after a successful issue or renewal. Output is appended to logs/certs.log.

set -euo pipefail

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Variables inherited from environment files
# .env.local: APP_ENV, CERTBOT_EMAIL (optional)
# env/prod/.env: DOMAIN, CERTBOT_STAGING

settings() {
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    LOCAL_ENV_FILE=".env.local"
    SHARED_ENV_FILE=".env"
    PROD_ENV_FILE="env/prod/.env"
    LOG_DIR="logs"
    LOG_FILE="${LOG_DIR}/certs.log"
    LOCK_FILE="${LOG_DIR}/certs.lock"
    MAX_LOG_SIZE=1048576
    WEBROOT="/var/www/certbot"
}

# ---------------------------------------------------------------------------
# Usage
# ---------------------------------------------------------------------------

usage() {
    cat <<USAGE
Usage: $(basename "$0") <command>

Manage the production certificate for DOMAIN. Only runs when APP_ENV=prod.

COMMANDS:
  issue     Request a new certificate, then reload nginx
  renew     Renew the certificate if it is due, then reload nginx
  status    Show the certificate and its expiry date
  help      Show this help message

EXAMPLES:
  $(basename "$0") status
  $(basename "$0") renew

REQUIREMENTS:
  - ${LOCAL_ENV_FILE} with APP_ENV=prod
  - The production stack running (./forge.sh up -d --wait)
  - flock (util-linux)

EXIT CODES:
  1  Project root not reachable
  2  Unknown command or invalid arguments
  3  Invalid production environment
  4  Log directory or lock not available
  5  Certbot or nginx command failed
USAGE
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logger() {
    local level="${1}"
    local message="${2}"

    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [${level}] ${message}" | tee -a "${LOG_FILE}" >&2
}

error() {
    logger "ERROR" "${1}"
    return 1
}

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

parse_arguments() {
    COMMAND="${1:-help}"

    [[ "$#" -le 1 ]] || { usage >&2; error "Expected one command"; return 1; }

    case "${COMMAND}" in
        -h|--help) COMMAND="help" ;;
        help|issue|renew|status) ;;
        *)
            usage >&2
            error "Unknown command: ${COMMAND}"
            return 1
            ;;
    esac
}

# ---------------------------------------------------------------------------
# Log file and lock
# ---------------------------------------------------------------------------

prepare_log() {
    umask 077

    mkdir -p "${LOG_DIR}" || { error "Cannot create ${LOG_DIR}"; return 1; }

    if [[ -f "${LOG_FILE}" && "$(wc -c < "${LOG_FILE}")" -ge "${MAX_LOG_SIZE}" ]]; then
        mv -f "${LOG_FILE}" "${LOG_FILE}.1" || { error "Cannot rotate ${LOG_FILE}"; return 1; }
    fi
}

acquire_lock() {
    command -v flock &> /dev/null || { error "flock is not installed"; return 1; }

    exec 9>> "${LOCK_FILE}" || { error "Cannot open ${LOCK_FILE}"; return 1; }
    flock -n 9 || { error "Another certs.sh command is running"; return 1; }
}

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

source_env_file() {
    local file="${1}"

    [[ -f "${file}" ]] || { error "Environment file '${file}' not found"; return 1; }

    # shellcheck disable=SC1090
    source "./${file}" || { error "Failed to load ${file}"; return 1; }
}

load_environment() {
    source_env_file "${LOCAL_ENV_FILE}" || return 1

    [[ "${APP_ENV:-}" == "prod" ]] || { error "Certificates can only be managed in production"; return 1; }

    source_env_file "${SHARED_ENV_FILE}" || return 1
    source_env_file "${PROD_ENV_FILE}" || return 1

    [[ -n "${DOMAIN:-}" ]] || { error "DOMAIN is not set in ${PROD_ENV_FILE}"; return 1; }

    case "${CERTBOT_STAGING:-}" in
        true|false) ;;
        *) error "CERTBOT_STAGING='${CERTBOT_STAGING:-}' is invalid; use true or false"; return 1 ;;
    esac
}

# ---------------------------------------------------------------------------
# Service wrappers
# ---------------------------------------------------------------------------

run_certbot() {
    ./forge.sh run --rm -T --no-deps certbot "$@" 2>&1 | tee -a "${LOG_FILE}"
}

run_nginx() {
    ./forge.sh exec -T nginx nginx "$@" 2>&1 | tee -a "${LOG_FILE}"
}

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

reload_nginx() {
    run_nginx -t || { error "nginx configuration test failed"; return 1; }
    run_nginx -s reload || { error "nginx reload failed"; return 1; }
}

issue_certificate() {
    local options=(
        certonly
        --webroot -w "${WEBROOT}"
        -d "${DOMAIN}" --cert-name "${DOMAIN}"
        --agree-tos --non-interactive
    )

    if [[ -n "${CERTBOT_EMAIL:-}" ]]; then
        options+=(--email "${CERTBOT_EMAIL}")
    else
        options+=(--register-unsafely-without-email)
    fi

    if [[ "${CERTBOT_STAGING}" == "true" ]]; then
        options+=(--staging)
    fi

    run_certbot "${options[@]}" || { error "Certificate issuance failed"; return 1; }
    reload_nginx
}

renew_certificate() {
    run_certbot renew --cert-name "${DOMAIN}" --quiet || { error "Certificate renewal failed"; return 1; }
    reload_nginx
}

certificate_status() {
    local output

    output="$(run_certbot certificates --cert-name "${DOMAIN}")" || { error "Certificate status failed"; return 1; }
    echo "${output}"

    # Certbot exits 0 even when the certificate does not exist.
    grep -Fxq "  Certificate Name: ${DOMAIN}" <<< "${output}" || { error "No certificate found for ${DOMAIN}"; return 1; }
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
    settings

    cd "${PROJECT_ROOT}" || return 1
    parse_arguments "$@" || return 2

    if [[ "${COMMAND}" == "help" ]]; then
        usage
        return 0
    fi

    prepare_log || return 4
    acquire_lock || return 4
    load_environment || return 3

    logger "INFO" "Running ${COMMAND} for ${DOMAIN}"

    case "${COMMAND}" in
        issue) issue_certificate || return 5 ;;
        renew) renew_certificate || return 5 ;;
        status) certificate_status || return 5 ;;
    esac

    logger "INFO" "Completed ${COMMAND} for ${DOMAIN}"
}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

main "$@"
