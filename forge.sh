#!/usr/bin/env bash
#
# forge.sh - manage the Budgie container stack.
#
# Loads the env layers (.env.local -> .env -> env/<APP_ENV>/.env), validates
# them, and runs docker compose with compose.yml plus the env overlay.

set -euo pipefail

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Variables inherited from environment files
# .env.local: APP_ENV
# .env: COMPOSE_PROJECT_NAME

settings() {
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    LOCAL_ENV_FILE=".env.local"
    EXAMPLE_ENV_FILE=".env.local.example"
    SHARED_ENV_FILE=".env"
    BASE_COMPOSE_FILE="compose.yml"
}

# ---------------------------------------------------------------------------
# Usage
# ---------------------------------------------------------------------------

usage() {
    cat <<EOF
Usage: $(basename "$0") <command> [args...]

Manage the Budgie container stack. APP_ENV in ${LOCAL_ENV_FILE} selects dev or prod.

COMMANDS:
  config [args]     Validate and print the merged compose configuration
  up [args]         Create and start services
  down [args]       Stop and remove services
  start [args]      Start existing services
  stop [args]       Stop services
  restart [args]    Restart services
  build [args]      Build service images
  rebuild           Build without cache and wait for services to be healthy
  ps [args]         List services
  logs [args]       Show service logs
  exec [args]       Run a command in a service
  run [args]        Run a one-off service command
  ensure-certificate-volumes
                    Create the production certificate volumes if missing
  psql [args]       Run psql in the postgres service
  redis [args]      Run redis-cli in the redis service
  celery [args]     Run a celery command in the worker service
  manage [args]     Run a Django management command
  shell [service]   Open a shell in a service (default: web)
  help              Show this help message

EXAMPLES:
  $(basename "$0") config
  $(basename "$0") config --services
  $(basename "$0") up -d --build --wait
  $(basename "$0") psql -c 'SELECT version();'
  $(basename "$0") redis ping
  $(basename "$0") celery inspect ping

REQUIREMENTS:
  - ${LOCAL_ENV_FILE} with every variable from ${EXAMPLE_ENV_FILE} filled in
    (copy it: cp ${EXAMPLE_ENV_FILE} ${LOCAL_ENV_FILE})
  - Docker Engine with the Compose plugin; user in the docker group

EXIT CODES:
  1  Project root not reachable
  2  Unknown command or invalid arguments
  3  Invalid ${LOCAL_ENV_FILE}
  4  Failed to load ${SHARED_ENV_FILE} or env/<APP_ENV>/.env
  5  Missing prerequisites or invalid compose configuration
  6  Command failed
EOF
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
# Arguments
# ---------------------------------------------------------------------------

parse_arguments() {
    COMMAND="${1:-help}"
    shift || true
    COMMAND_ARGS=("$@")

    case "${COMMAND}" in
        -h|--help) COMMAND="help" ;;
        help|config|up|down|start|stop|restart|build|rebuild|ps|logs|exec|run|ensure-certificate-volumes|psql|redis|celery|manage|shell) ;;
        *)
            usage >&2
            error "Unknown command: ${COMMAND}"
            return 1
            ;;
    esac
}

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

source_env_file() {
    local file="${1}"

    [[ -f "${file}" ]] || { error "Environment file '${file}' not found"; return 1; }

    logger "INFO" "Loading ${file}"

    # shellcheck disable=SC1090
    source "${file}" || { error "Failed to load ${file}"; return 1; }
}

load_local_environment() {
    if [[ ! -f "${LOCAL_ENV_FILE}" ]]; then
        error "${LOCAL_ENV_FILE} not found. Create it: cp ${EXAMPLE_ENV_FILE} ${LOCAL_ENV_FILE}"
        return 1
    fi

    source_env_file "${LOCAL_ENV_FILE}" || return 1
}

validate_local_environment() {
    # Every variable declared in the example must be non-empty in .env.local.
    local name
    local missing=0

    while read -r name; do
        if [[ -z "${!name:-}" ]]; then
            logger "ERROR" "${name} is missing or empty in ${LOCAL_ENV_FILE}"
            missing=1
        fi
    done < <(sed -nE 's/^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=.*/\2/p' "${EXAMPLE_ENV_FILE}")

    [[ "${missing}" -eq 0 ]] || { error "Fill in ${LOCAL_ENV_FILE} (see ${EXAMPLE_ENV_FILE})"; return 1; }

    case "${APP_ENV}" in
        dev|prod) ;;
        *) error "APP_ENV='${APP_ENV}' is invalid; use dev or prod"; return 1 ;;
    esac
}

load_stack_environment() {
    TARGET_COMPOSE_FILE="env/${APP_ENV}/compose.yml"

    source_env_file "${SHARED_ENV_FILE}" || return 1
    source_env_file "env/${APP_ENV}/.env" || return 1
}

# ---------------------------------------------------------------------------
# Prerequisites
# ---------------------------------------------------------------------------

check_prerequisites() {
    local file

    command -v docker &> /dev/null || { error "Docker is not installed"; return 1; }
    docker compose version &> /dev/null || { error "Docker Compose plugin is not installed"; return 1; }

    if [[ "${EUID}" -ne 0 ]] && ! id -nG "${USER}" | tr ' ' '\n' | grep -qx "docker"; then
        error "User '${USER}' is not in the docker group: sudo usermod -aG docker ${USER}, then log in again"
        return 1
    fi

    docker info &> /dev/null || { error "Docker daemon is not running or not reachable"; return 1; }

    for file in "${BASE_COMPOSE_FILE}" "${TARGET_COMPOSE_FILE}"; do
        [[ -f "${file}" ]] || { error "Compose file '${file}' not found"; return 1; }
    done

    if ! compose config --quiet &> /dev/null; then
        error "Invalid Docker Compose configuration:"
        compose config --quiet || true
        return 1
    fi
}

ensure_certificate_volumes() {
    docker volume create --name "${LETSENCRYPT_VOLUME_NAME}" > /dev/null || return 1
    docker volume create --name "${ACME_VOLUME_NAME}" > /dev/null || return 1
}

# ---------------------------------------------------------------------------
# Compose wrapper
# ---------------------------------------------------------------------------

compose() {
    # --env-file /dev/null: interpolate only from the sourced shell environment,
    # never from .env, which contains shell syntax Compose cannot parse.
    docker compose \
        --progress plain \
        --project-name "${COMPOSE_PROJECT_NAME}" \
        --project-directory "${PROJECT_ROOT}" \
        --env-file /dev/null \
        --file "${BASE_COMPOSE_FILE}" \
        --file "${TARGET_COMPOSE_FILE}" \
        "$@"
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

    load_local_environment || return 3
    validate_local_environment || return 3
    load_stack_environment || return 4

    if [[ "${COMMAND}" == "ensure-certificate-volumes" ]]; then
        if [[ "${#COMMAND_ARGS[@]}" -ne 0 ]]; then
            logger "ERROR" "Usage: $(basename "$0") ensure-certificate-volumes"
            return 2
        fi
        if [[ "${APP_ENV}" != "prod" ]]; then
            logger "ERROR" "Certificate volumes can only be created in production"
            return 6
        fi
        if ! command -v docker &> /dev/null; then
            logger "ERROR" "Docker is not installed"
            return 5
        fi
        if ! docker info &> /dev/null; then
            logger "ERROR" "Docker daemon is not running or not reachable"
            return 5
        fi

        ensure_certificate_volumes || return 6
        return 0
    fi

    check_prerequisites || return 5

    case "${COMMAND}" in
        config|up|down|start|stop|restart|build|ps|logs|exec|run)
            compose "${COMMAND}" "${COMMAND_ARGS[@]}" || return 6
            ;;
        rebuild)
            if [[ "${#COMMAND_ARGS[@]}" -ne 0 ]]; then
                error "Usage: $(basename "$0") rebuild" || return 2
            fi

            compose build --no-cache || return 6
            compose up --detach --wait || return 6
            ;;
        psql)
            local exec_args=()

            if [[ ! -t 0 || ! -t 1 ]]; then
                exec_args=(-T)
            fi

            compose exec "${exec_args[@]}" postgres \
                psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" "${COMMAND_ARGS[@]}" || return 6
            ;;
        redis)
            local exec_args=()

            if [[ ! -t 0 || ! -t 1 ]]; then
                exec_args=(-T)
            fi

            # REDISCLI_AUTH in the container supplies the password.
            compose exec "${exec_args[@]}" redis redis-cli "${COMMAND_ARGS[@]}" || return 6
            ;;
        celery)
            local exec_args=()

            if [[ ! -t 0 || ! -t 1 ]]; then
                exec_args=(-T)
            fi

            compose exec "${exec_args[@]}" worker celery -A config "${COMMAND_ARGS[@]}" || return 6
            ;;
        manage)
            local exec_args=()

            if [[ ! -t 0 || ! -t 1 ]]; then
                exec_args=(-T)
            fi

            compose exec "${exec_args[@]}" web \
                python manage.py "${COMMAND_ARGS[@]}" || return 6
            ;;
        shell)
            if [[ "${#COMMAND_ARGS[@]}" -gt 1 ]]; then
                error "Usage: $(basename "$0") shell [service]"
                return 2
            fi

            compose exec "${COMMAND_ARGS[0]:-web}" sh || return 6
            ;;
    esac
}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

main "$@"
