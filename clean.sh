cd $(dirname $0)

find . -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".venv" \) -exec rm -rf {} +
find . -type f \( -name '*.tmp' -o -name '*.log' -o -name '*.pyc' \) -exec rm -rf {} +
