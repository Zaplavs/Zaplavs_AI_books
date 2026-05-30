import customtkinter as ctk
import threading
import subprocess
import json
import os
import re
from pathlib import Path

# Setup appearance
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class BookApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Book Generator MVP")
        self.geometry("900x600")

        # --- State Management Setup ---
        self.project_dir = Path("./my_book")
        self.state_file = self.project_dir / "book.json"
        self.current_text = ""
        self.ensure_project_dir()

        # --- Layout Config ---
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- Sidebar (Left Panel) ---
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(4, weight=1)

        self.logo_label = ctk.CTkLabel(self.sidebar_frame, text="BookGen", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10))

        self.new_project_btn = ctk.CTkButton(self.sidebar_frame, text="Новый проект", command=self.new_project)
        self.new_project_btn.grid(row=1, column=0, padx=20, pady=10)

        self.chapter1_btn = ctk.CTkButton(self.sidebar_frame, text="Глава 1", fg_color="transparent", border_width=1, text_color=("gray10", "#DCE4EE"))
        self.chapter1_btn.grid(row=2, column=0, padx=20, pady=5)

        self.chapter2_btn = ctk.CTkButton(self.sidebar_frame, text="Глава 2", fg_color="transparent", border_width=1, text_color=("gray10", "#DCE4EE"))
        self.chapter2_btn.grid(row=3, column=0, padx=20, pady=5)

        # --- Main Workspace (Right Panel) ---
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        # Text Box for book content
        self.textbox = ctk.CTkTextbox(self.main_frame, wrap="word", font=ctk.CTkFont(size=14))
        self.textbox.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, 20))

        # Bottom controls: Entry and Generate button
        self.prompt_entry = ctk.CTkEntry(self.main_frame, placeholder_text="О чем пишем дальше?", font=ctk.CTkFont(size=14))
        self.prompt_entry.grid(row=1, column=0, sticky="ew", padx=(0, 10))

        self.generate_btn = ctk.CTkButton(self.main_frame, text="Сгенерировать", command=self.start_generation)
        self.generate_btn.grid(row=1, column=1)

        # --- Load Initial State ---
        self.load_state()

    def ensure_project_dir(self):
        """Создает папку проекта, если её нет."""
        self.project_dir.mkdir(parents=True, exist_ok=True)
        if not self.state_file.exists():
            self.save_state("")

    def save_state(self, text: str):
        """Сохраняет текущий текст в book.json."""
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump({"text": text}, f, ensure_ascii=False, indent=4)

    def load_state(self):
        """Загружает текст из book.json и отображает его."""
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.current_text = data.get("text", "")
                    self.textbox.insert("0.0", self.current_text)
            except json.JSONDecodeError:
                self.current_text = ""

    def new_project(self):
        """Очищает текущий проект."""
        self.current_text = ""
        self.textbox.delete("0.0", "end")
        self.save_state(self.current_text)

    def start_generation(self):
        """Запускает процесс генерации в отдельном потоке."""
        prompt_text = self.prompt_entry.get().strip()
        if not prompt_text:
            return

        # Блокируем UI
        self.generate_btn.configure(state="disabled", text="Генерация...")
        self.prompt_entry.configure(state="disabled")

        # Запускаем поток
        threading.Thread(target=self.run_qwen_thread, args=(prompt_text,), daemon=True).start()

    def run_qwen_thread(self, prompt_text: str):
        """Функция, выполняемая в отдельном потоке. Вызывает CLI и обрабатывает результат."""
        generated_text = call_qwen(prompt_text)

        # Безопасно обновляем UI через .after()
        self.after(0, self.finish_generation, generated_text)

    def finish_generation(self, generated_text: str):
        """Возвращает UI в исходное состояние и добавляет текст."""
        # Добавляем текст
        if generated_text:
            new_content = f"\n\n--- Prompt: {self.prompt_entry.get()} ---\n{generated_text}"
            if not self.textbox.get("0.0", "end").strip():
                new_content = new_content.strip() # Remove leading newlines if empty
            self.textbox.insert("end", new_content)
            self.current_text = self.textbox.get("0.0", "end").strip()
            self.save_state(self.current_text)

        # Разблокируем UI
        self.generate_btn.configure(state="normal", text="Сгенерировать")
        self.prompt_entry.configure(state="normal")
        self.prompt_entry.delete(0, "end")

def clean_output(raw_text: str) -> str:
    """Очищает вывод от ANSI-кодов и лишнего мусора."""
    # Удаляем ANSI escape sequences (цвета, управление курсором и т.д.)
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    cleaned = ansi_escape.sub('', raw_text)

    # Опционально можно убрать пути/приглашения (если qwen-cli их выводит)
    lines = cleaned.splitlines()
    useful_lines = [line for line in lines if not line.strip().startswith(('>', '/quit'))]
    return "\n".join(useful_lines).strip()

def call_qwen(prompt_text: str) -> str:
    """Вызывает qwen-cli, передает промпт и возвращает ответ."""
    # Определяем команду в зависимости от ОС
    cmd = "qwen.cmd" if os.name == "nt" else "qwen"

    # Подготавливаем payload: промпт + команда выхода
    input_payload = f"{prompt_text}\n/quit\n"

    try:
        # Вызываем CLI-утилиту
        result = subprocess.run(
            [cmd],
            input=input_payload,
            text=True,
            capture_output=True,
            encoding='utf-8',
            errors='replace'
        )

        raw_output = result.stdout
        if not raw_output and result.stderr:
            raw_output = result.stderr

        return clean_output(raw_output)
    except FileNotFoundError:
        return f"Ошибка: Утилита '{cmd}' не найдена в PATH."
    except Exception as e:
        return f"Произошла ошибка при вызове qwen: {str(e)}"

if __name__ == "__main__":
    app = BookApp()
    app.mainloop()
