# Car CV Evaluation MVP

Локальный сервис оценки повреждений автомобиля по фотографии. ASP.NET Core обслуживает страницу загрузки и Swagger, сохраняет фото в файл и запускает Python-пайплайн на моделях из ноутбуков. Результаты каждой модели выводятся отдельно.

## Быстрый запуск

Понадобятся .NET SDK 9, Python 3.10+ и файлы моделей из раздела ниже. Выполните в PowerShell:

```powershell
git clone https://github.com/kochkaqqq/car-cv-evaluation-mvp.git
cd car-cv-evaluation-mvp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r src/Infrastructure/Python/requirements.txt
$env:PhotoPipeline__PythonExecutable = (Resolve-Path .\.venv\Scripts\python.exe).Path
dotnet run --project src/Web --no-launch-profile -- --urls http://localhost:5000
```

Откройте [страницу оценки](http://localhost:5000/), выберите JPEG, PNG или WebP до 20 МиБ и нажмите **Оценить фото**. В результатах можно раскрыть оценки моделей и выбрать разметку поверх фотографии. Для прямого запроса используйте [Swagger](http://localhost:5000/swagger), метод `POST /api/evaluations` и поле формы `photo`.

## Модели

Если у вас есть исходная папка `models` из проекта с ноутбуками, скопируйте её в корень клона или укажите её полный путь через `PhotoPipeline__ModelsPath`. Сервис читает веса локально, поэтому подготовьте следующие файлы до первого запроса:

| Путь в `models` | Источник |
| --- | --- |
| `yolo11n.pt` | [Ultralytics YOLO11n](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt) |
| `damage segmentation.pt` | Чекпойнт сегментации из исходного проекта с ноутбуками |
| `yoloe-11s-seg.pt` | [Ultralytics YOLOE](https://github.com/ultralytics/assets/releases/download/v8.3.0/yoloe-11s-seg.pt) |
| `yoloe-11s-damage-prompts.npz` | Текстовые эмбеддинги YOLOE из исходного проекта с ноутбуками |
| `clip/` | Локальный кеш [CLIP ViT-B/32](https://huggingface.co/openai/clip-vit-base-patch32) |
| `siglip2/` | Локальный кеш [SigLIP 2 Base](https://huggingface.co/google/siglip2-base-patch16-224) |

Чтобы заполнить кеши Hugging Face после установки Python-зависимостей, выполните команды из корня клона. Формат кеша создаёт [команда `hf download`](https://huggingface.co/docs/huggingface_hub/guides/cli).

```powershell
.\.venv\Scripts\hf.exe download openai/clip-vit-base-patch32 config.json preprocessor_config.json pytorch_model.bin tokenizer.json tokenizer_config.json special_tokens_map.json vocab.json merges.txt --cache-dir models/clip
.\.venv\Scripts\hf.exe download google/siglip2-base-patch16-224 config.json preprocessor_config.json model.safetensors tokenizer.json tokenizer_config.json special_tokens_map.json --cache-dir models/siglip2
```

Для полного пайплайна нужны оба файла из исходного проекта. Веса, кеши, наборы фото и пользовательские загрузки хранятся локально. Загруженные через API фотографии по умолчанию остаются в `src/uploads`. Папку можно изменить через `PhotoPipeline__UploadsPath`.

## Пайплайн

1. **YOLO11n** находит автомобили на фото с учётом ориентации EXIF. Скрипт выбирает самый большой автомобиль среди найденных с уверенностью от 25% и вырезает его область. Если автомобиля нет, API возвращает результат детектора и пропускает анализ повреждений.
2. **YOLO-seg и YOLOE** независимо сегментируют повреждения на вырезанной области. В ответе у каждой модели есть классы, уверенность, прямоугольники и контуры в координатах этой области.
3. **CLIP и SigLIP 2** независимо оценивают серьёзность и типы повреждений с помощью текстовых описаний. Типы с оценкой от 60% попадают в список `flags` соответствующей модели.
4. **ASP.NET Core** получает JSON от скрипта и отдаёт имя сохранённого файла и результаты моделей. Скрипт запускается на каждый запрос и использует CUDA при её доступности в PyTorch или CPU.

Решение [`src/CarEvaluation.sln`](src/CarEvaluation.sln) состоит из `Domain` с моделями результата, `Application` со сценарием оценки, `Infrastructure` с сохранением фото и запуском Python и `Web` со страницей, API и Swagger. Структура основана на [шаблоне Clean Architecture Джейсона Тейлора](https://github.com/jasontaylordev/CleanArchitecture/tree/main/src).
