## Запуск
Из корня проекта в терминале:

```bash
python3 -m pip install -r requirements-ui.txt
PYTHONPATH=src python3 -m verifier_ui.app
```

Откройте http://127.0.0.1:8765 в браузере. Для другого порта добавьте `--port 8766`.
Для остановки нажмите Ctrl+C в терминале.
