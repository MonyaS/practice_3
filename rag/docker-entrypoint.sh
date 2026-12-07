#!/bin/sh
# Роль контейнера: api | migrate. Будь-що інше виконується як команда.
#
# RUN_MIGRATIONS=1 (виставляється в ConfigMap для k8s) — роль api
# спершу накочують alembic. Спільна бібліотека cicd не вміє створювати k8s Job,
# тож окремого кроку міграцій у деплої немає. Паралельний запуск безпечний:
# migrations/env.py бере session-level advisory lock, тож перший под мігрує,
# решта чекають і бачать схему вже на head. Порядок компонентів значення не має.
set -e

ROLE="${1:-api}"
[ $# -gt 0 ] && shift

run_migrations() {
    [ "${RUN_MIGRATIONS:-0}" = "1" ] || return 0
    echo "Applying database migrations (RUN_MIGRATIONS=1)..."
    (cd src && alembic upgrade head)
}

case "$ROLE" in
  api)
    run_migrations
    exec python src/app.py "$@"
    ;;
  migrate)
    cd src && exec alembic upgrade head "$@"
    ;;
  *)
    exec "$ROLE" "$@"
    ;;
esac
