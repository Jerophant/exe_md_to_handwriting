from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from renderer import convert_file_to_pdf, check_fonts


def choose_input_files(root):
    files = filedialog.askopenfilenames(
        parent=root,
        title="Seleziona uno o più file .txt o .md",
        filetypes=[
            ("File TXT e Markdown", "*.txt *.md"),
            ("File TXT", "*.txt"),
            ("File Markdown", "*.md"),
        ]
    )
    return [Path(file) for file in files]


def choose_output_base_folder(root):
    folder = filedialog.askdirectory(
        parent=root,
        title="Scegli dove salvare la cartella output"
    )
    return Path(folder) if folder else None


def ask_output_folder_name(root):
    folder_name = simpledialog.askstring(
        "Nome cartella",
        "Inserisci il nome della cartella output:",
        parent=root
    )

    if not folder_name:
        return None

    folder_name = folder_name.strip()
    invalid_chars = r'<>:"/\|?*'

    for ch in invalid_chars:
        folder_name = folder_name.replace(ch, "_")

    return folder_name


def create_output_folder(base_folder, folder_name):
    output_folder = base_folder / folder_name

    if output_folder.exists():
        i = 1
        while True:
            new_folder = base_folder / f"{folder_name}_{i}"
            if not new_folder.exists():
                output_folder = new_folder
                break
            i += 1

    output_folder.mkdir(parents=True)
    return output_folder


def create_progress_window(root, total_files):
    progress_window = tk.Toplevel(root)
    progress_window.title("Conversione in corso")
    progress_window.geometry("430x150")
    progress_window.resizable(False, False)

    label = tk.Label(
        progress_window,
        text="Preparazione conversione...",
        font=("Arial", 11)
    )
    label.pack(pady=(20, 10))

    progress = ttk.Progressbar(
        progress_window,
        orient="horizontal",
        length=350,
        mode="determinate",
        maximum=total_files
    )
    progress.pack(pady=10)

    percent_label = tk.Label(
        progress_window,
        text="0%",
        font=("Arial", 10)
    )
    percent_label.pack()

    progress_window.update()

    return progress_window, label, progress, percent_label


def update_progress(root, label, progress, percent_label, current, total, filename):
    progress["value"] = current
    percent = int((current / total) * 100)

    label.config(text=f"Conversione: {filename}")
    percent_label.config(text=f"{percent}%  ({current}/{total})")

    root.update_idletasks()


def main():
    root = tk.Tk()
    root.withdraw()

    try:
        check_fonts()
    except Exception as e:
        messagebox.showerror("Errore font", str(e), parent=root)
        root.destroy()
        sys.exit(1)

    messagebox.showinfo(
        "Selezione file",
        "Seleziona i file .txt o .md da convertire in appunti scritti a mano.",
        parent=root
    )

    selected_files = choose_input_files(root)

    if not selected_files:
        messagebox.showinfo(
            "Operazione annullata",
            "Nessun file selezionato.",
            parent=root
        )
        root.destroy()
        return

    output_base_folder = choose_output_base_folder(root)

    if output_base_folder is None:
        messagebox.showinfo(
            "Operazione annullata",
            "Nessuna cartella output selezionata.",
            parent=root
        )
        root.destroy()
        return

    folder_name = ask_output_folder_name(root)

    if folder_name is None:
        messagebox.showinfo(
            "Operazione annullata",
            "Nome cartella non inserito.",
            parent=root
        )
        root.destroy()
        return

    output_folder = create_output_folder(output_base_folder, folder_name)

    total_files = len(selected_files)

    progress_window, label, progress, percent_label = create_progress_window(
        root,
        total_files
    )

    errors = []

    for index, file_path in enumerate(selected_files, start=1):
        update_progress(
            root,
            label,
            progress,
            percent_label,
            index - 1,
            total_files,
            file_path.name
        )

        try:
            convert_file_to_pdf(file_path, output_folder)
        except Exception as e:
            errors.append(f"{file_path.name}: {e}")

        update_progress(
            root,
            label,
            progress,
            percent_label,
            index,
            total_files,
            file_path.name
        )

    progress_window.destroy()

    if errors:
        messagebox.showwarning(
            "Conversione completata con errori",
            "Alcuni file non sono stati convertiti:\n\n" + "\n".join(errors),
            parent=root
        )
    else:
        messagebox.showinfo(
            "Conversione completata",
            f"PDF salvati in:\n{output_folder}",
            parent=root
        )

    root.destroy()


if __name__ == "__main__":
    main()