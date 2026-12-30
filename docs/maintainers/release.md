# Release commands

The [release script](../../.github/scripts/release.py) invokes Git to verify revisions, Helm to lint, package and render a chart, and Docker Buildx to print the image plan, publish a verified target and inspect its digest. The [release guide](../releases.md) describes the preview and publication paths.

The default is `docker buildx`. For a standalone installation, put its directory on the runner's trusted `PATH`. Set `BUILDX` to `buildx`, `docker-buildx`, or an absolute path that resolves to the same executable found on that path. A mismatched executable stops the plan.

The file-specific Ruff S603 exception in [pyproject.toml](../../pyproject.toml) covers these checked commands. Each call passes an argument vector directly. Keep the list of verbs explicit and keep publication separate from preview. A preview ends the Bake command with `--print` and cannot call the publishing command through the release entry point.

## دستورهای انتشار

[برنامهٔ انتشار](../../.github/scripts/release.py) شناسهٔ نسخه را با Git بررسی می‌کند و با Helm نمودار را می‌سنجد، بسته‌بندی و آماده می‌کند. Docker Buildx برنامهٔ ساخت را نمایش می‌دهد و در فرایند انتشار، تصویر تأییدشده را بارگذاری و شناسهٔ آن را بررسی می‌کند. [راهنمای انتشار](../releases.md) مراحل پیش‌نمایش و انتشار را شرح می‌دهد.

دستور پیش‌فرض `docker buildx` است. برای اجرای مستقل، پوشهٔ برنامه را در `PATH` مورد اعتماد اجراکننده قرار دهید. مقدار `BUILDX` باید `buildx` یا `docker-buildx` یا مسیر مطلق همان برنامه در `PATH` باشد. اگر مسیرها به برنامه‌های متفاوت برسند کار متوقف می‌شود.

استثنای S603 در [تنظیمات Ruff](../../pyproject.toml) برای همین پرونده است. هر دستور آرگومان‌های خود را جداگانه و بدون پوسته دریافت می‌کند. فهرست دستورها را صریح نگه دارید و انتشار را از پیش‌نمایش جدا کنید. دستور Bake در پیش‌نمایش به `--print` ختم می‌شود و از مسیر پیش‌نمایش نمی‌توان تصویر را منتشر کرد.
