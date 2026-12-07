#!/usr/bin/env bash
# Запуск на edge под team15.
set -eo pipefail

case "${1:-}" in
    '') replace=false ;;
    --replace) replace=true ;;
    *) echo "Использование: bash run.sh [--replace]" >&2; exit 2 ;;
esac
[[ $# -le 1 && $(id -un) == team15 ]] || { echo "Запустите на edge под team15 с указанными в README параметрами" >&2; exit 2; }

source /usr/cloudberry-db/cloudberry-env.sh
set -u
here=$(cd -- "$(dirname -- "$0")" && pwd)
source_csv=/srv/gpfdist/taxi_small.csv
team_dir=/srv/gpfdist/team15
db=(psql -X -w -v ON_ERROR_STOP=1 -P pager=off -h team-05-nn -U team15 -d idp)

# Два одновременных запуска из-под team15 не должны обновлять одни таблицы.
exec 9>"$HOME/.hw6-cloudberry.lock"
flock -n 9 || { echo "Уже идет другой запуск ДЗ №6" >&2; exit 1; }
"${db[@]}" -c 'SELECT current_user, current_database(), current_schema();'

csv=$(mktemp "$team_dir/hw6-XXXXXXXX.csv")
trap 'rm -f -- "$csv"' EXIT
cp -- "$source_csv" "$csv"
chmod 644 "$csv"

# Считаем CSV-записи, а не физические строки с заголовком.
rows=$(python3 - "$csv" <<'PY'
import csv
import sys

with open(sys.argv[1], newline="", encoding="utf-8") as file:
    reader = csv.reader(file)
    columns = "pickup_day pickup_zone_id passenger_count trip_distance amount_cents vendor_id pickup_at dropoff_at".split()
    if next(reader, []) != columns:
        sys.exit("Заголовок CSV не соответствует схеме")
    print(sum(1 for _ in reader))
PY
)
bytes=$(stat -c %s "$csv")
echo "CSV: $rows записей, $bytes байт"
url="gpfdist://team-05-en:8081/team15/${csv##*/}"
"${db[@]}" --single-transaction -v source_url="$url" -v csv_rows="$rows" -v replace="$replace" \
    -f "$here/sql/01_load.sql" -f "$here/sql/02_analytics.sql" -f "$here/sql/03_verify.sql"

rm -- "$csv"
trap - EXIT
echo "Готово: данные и витрина сохранены, временная копия CSV удалена."
