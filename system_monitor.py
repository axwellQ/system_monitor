import psutil
import time
import sys
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.progress import Progress, BarColumn, TextColumn
from rich.style import Style
from rich.console import Console

# --- 1. НАСТРОЙКА И КОНСОЛЬ ---
console = Console()
REFRESH_RATE = 1.0  # Обновление каждую секунду

# Определяем стили
LOW_STYLE = Style(color="green")
HIGH_STYLE = Style(color="red", bold=True)
MID_STYLE = Style(color="yellow")


def get_style(percent):
    """Возвращает стиль в зависимости от процента использования."""
    if percent > 80:
        return HIGH_STYLE
    elif percent > 50:
        return MID_STYLE
    return LOW_STYLE


# --- 2. ФУНКЦИИ СБОРА ДАННЫХ ---

def get_overall_metrics():
    """Собирает общие метрики (CPU, RAM, Disk, Net)."""

    cpu_usage = psutil.cpu_percent(interval=None)
    ram_stats = psutil.virtual_memory()
    disk_stats = psutil.disk_usage('/')

    # Расчет сетевого трафика (требует 0.5с интервала)
    net_io = psutil.net_io_counters()

    return {
        'cpu_usage': cpu_usage,
        'ram_percent': ram_stats.percent,
        'ram_total': ram_stats.total / (1024 ** 3),
        'ram_used': ram_stats.used / (1024 ** 3),
        'disk_percent': disk_stats.percent,
        'disk_free': disk_stats.free / (1024 ** 3),
        'net_recv': net_io.bytes_recv,
        'net_sent': net_io.bytes_sent,
    }


def get_cpu_per_core_metrics():
    """Собирает использование CPU по каждому ядру."""
    # psutil.cpu_percent(interval=None, percpu=True)
    return psutil.cpu_percent(interval=None, percpu=True)


def get_top_processes():
    """Собирает топ-5 процессов по использованию CPU."""
    processes = []

    # Получаем все процессы и сортируем их по CPU
    for proc in psutil.process_iter(['name', 'cpu_percent', 'memory_percent']):
        try:
            # Убедитесь, что процесс активен
            if proc.info['cpu_percent'] > 0:
                processes.append({
                    'name': proc.info['name'],
                    'cpu': proc.info['cpu_percent'],
                    'mem': proc.info['memory_percent'],
                })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    # Сортируем по CPU (от большего к меньшему) и берем топ-5
    processes.sort(key=lambda x: x['cpu'], reverse=True)
    return processes[:5]


# --- 3. ФУНКЦИИ РЕНДЕРИНГА (UI) ---

def render_summary(metrics):
    """Рендерит блок сводки (CPU, RAM, Disk)."""

    ram_label = f"RAM: {metrics['ram_used']:.1f}/{metrics['ram_total']:.1f} GB"

    table = Table(title="Общая Сводка", title_style="bold underline white")
    table.add_column("Метрика", style="dim", justify="left")
    table.add_column("Значение", justify="left")
    table.add_column("Бар", style="white")

    # CPU
    cpu_bar = Progress(BarColumn(bar_width=25), TextColumn(f"CPU: {metrics['cpu_usage']:.1f}%"))
    cpu_bar.add_task("", completed=metrics['cpu_usage'], style=get_style(metrics['cpu_usage']))
    table.add_row("[bold magenta]CPU[/bold magenta]", f"{metrics['cpu_usage']:.1f}%", cpu_bar)

    # RAM
    ram_bar = Progress(BarColumn(bar_width=25), TextColumn(f"{ram_label} ({metrics['ram_percent']:.1f}%)"))
    ram_bar.add_task("", completed=metrics['ram_percent'], style=get_style(metrics['ram_percent']))
    table.add_row("[bold cyan]RAM[/bold cyan]", f"{metrics['ram_percent']:.1f}%", ram_bar)

    # Disk
    disk_bar = Progress(BarColumn(bar_width=25), TextColumn(f"Disk: {metrics['disk_percent']:.1f}%"))
    disk_bar.add_task("", completed=metrics['disk_percent'], style=get_style(metrics['disk_percent']))
    table.add_row("[yellow]Disk[/yellow]", f"{metrics['disk_percent']:.1f}%", disk_bar)

    return Panel(table, title="[bold blue]Сводные показатели[/bold blue]")


def render_cpu_cores(cpu_cores):
    """Рендерит использование каждого ядра CPU."""

    table = Table(title="Ядра CPU", title_style="bold underline white", show_header=False)
    table.add_column("Ядро", style="dim", justify="left")
    table.add_column("Бар", style="white")

    for i, usage in enumerate(cpu_cores):
        core_bar = Progress(BarColumn(bar_width=40), TextColumn(f"Core {i}: {usage:.1f}%"))
        core_bar.add_task(f"Core {i}", completed=usage, style=get_style(usage))
        table.add_row(f"Core [bold]{i}[/bold]", core_bar)

    return Panel(table, title="[bold blue]Детализация CPU (По ядрам)[/bold blue]")


def render_top_processes(processes):
    """Рендерит таблицу топ-5 процессов по использованию CPU."""

    table = Table(title="Топ-5 Активных Процессов", title_style="bold underline white")
    table.add_column("Процесс", style="bold magenta", max_width=20)
    table.add_column("CPU %", justify="right")
    table.add_column("MEM %", justify="right")

    if not processes:
        table.add_row("Нет активных процессов", "", "")

    for proc in processes:
        cpu_style = get_style(proc['cpu'])
        mem_style = get_style(proc['mem'])

        table.add_row(
            proc['name'],
            f"[{cpu_style.color}]{proc['cpu']:.1f}[/]",
            f"[{mem_style.color}]{proc['mem']:.1f}[/]"
        )

    return Panel(table, title="[bold blue]Активность[/bold blue]")


# --- 4. ГЛАВНАЯ ФУНКЦИЯ ---

def main_monitor():
    """Основная функция мониторинга, использующая rich.Live для обновления экрана."""

    # Хранение сетевых байтов для расчета скорости
    prev_net_io = psutil.net_io_counters()

    # Live управляет обновлением экрана (screen=True очищает его при каждом цикле)
    with Live(screen=True, refresh_per_second=int(1 / REFRESH_RATE)) as live:

        while True:
            try:
                # 1. Сбор данных
                current_net_io = psutil.net_io_counters()
                metrics = get_overall_metrics()
                cpu_cores = get_cpu_per_core_metrics()
                processes = get_top_processes()

                # 2. Расчет скорости сети
                # Скорость = (разница байтов) / (интервал времени)
                rx_speed = (current_net_io.bytes_recv - prev_net_io.bytes_recv) / REFRESH_RATE
                tx_speed = (current_net_io.bytes_sent - prev_net_io.bytes_sent) / REFRESH_RATE

                def format_bytes_per_sec(bytes_val):
                    return f"{bytes_val / (1024 * 1024):.2f} MB/s"

                # 3. Обновление предыдущих значений для следующего цикла
                prev_net_io = current_net_io

                # 4. Создание макета (Layout)

                # Левая колонка
                left_panel = Table.grid()
                left_panel.add_row(render_summary(metrics))

                # Нижний ряд для CPU Cores и Processes
                bottom_row = Table.grid(expand=True)
                bottom_row.add_row(
                    render_cpu_cores(cpu_cores),
                    render_top_processes(processes)
                )

                # Главный макет (Все в одной таблице)
                main_layout = Layout()

                # Header
                current_time = datetime.now().strftime("%H:%M:%S")
                net_panel = Panel(
                    f"[green]⬇️ {format_bytes_per_sec(rx_speed)}[/] | [red]⬆️ {format_bytes_per_sec(tx_speed)}[/]",
                    title=f"[bold white]Net Speed ({current_time})[/bold white]",
                    border_style="bold yellow"
                )

                main_layout.split_column(
                    Layout(net_panel, size=3, name="header"),
                    Layout(left_panel, size=15, name="summary"),
                    Layout(bottom_row, name="details")
                )

                # 5. Обновление Live-вывода
                live.update(main_layout)

                # 6. Пауза
                time.sleep(REFRESH_RATE)

            except KeyboardInterrupt:
                console.print("\n\n[bold red]Мониторинг остановлен пользователем.[/bold red]")
                sys.exit()
            except Exception as e:
                console.print(f"\n\n[bold red]Критическая ошибка:[/bold red] {e}")
                sys.exit()


if __name__ == "__main__":
    from datetime import datetime

    main_monitor()