import os
import sys
from threading import Thread
from tkinter import messagebox

import customtkinter as ctk
import ollama

import sorter_core as core
import theme
from cli import DEFAULT_DEST


class FrankenSorterApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("FrankenSorter")
        self.geometry("760x820")
        self.minsize(700, 760)

        # keep state on the instance so the buttons can lock themselves while a
        # sort is mid-flight, otherwise people spam-click and kick off two runs.
        self.source_folder = ""

        self.dest_folder = DEFAULT_DEST

        # the last preview, waiting for a yes. changing either folder bins it.
        self.plan = None

        self.stop_requested = False
        self.is_running = False

        self.mode = "dark"
        self.status_kind = "neg"

        self.build_fonts()
        self.build_ui()
        self.apply_theme()

        # ping the model on a daemon thread so the window still opens instantly
        # even if ollama is slow to answer. daemon means it dies with the app.
        Thread(target=self.check_ai_connection, daemon=True).start()

    @property
    def palette(self):
        return theme.PALETTES[self.mode]

    def build_fonts(self):
        """bricolage reads, martian counts, see theme.py for the full mapping."""
        self.font_wordmark = ctk.CTkFont(family=theme.FONT_MONO, size=20, weight="bold")
        self.font_tagline = ctk.CTkFont(family=theme.FONT_BODY, size=14)
        self.font_eyebrow = ctk.CTkFont(family=theme.FONT_MONO, size=11, weight="bold")
        self.font_body = ctk.CTkFont(family=theme.FONT_BODY, size=13)
        self.font_button = ctk.CTkFont(family=theme.FONT_SUBHEADING, size=13)
        self.font_mono_num = ctk.CTkFont(family=theme.FONT_MONO, size=13)
        self.font_log = ctk.CTkFont(family=theme.FONT_BODY, size=12)

    # --- ui construction ---------------------------------------------------

    def build_ui(self):
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.pack(fill="both", expand=True, padx=30, pady=24)

        self.build_header(self.main_frame)
        self.build_panel_row(self.main_frame)
        self.build_options_row(self.main_frame)
        self.build_progress_row(self.main_frame)
        self.build_activity_panel(self.main_frame)
        self.build_footer(self.main_frame)

    def build_header(self, parent):
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", pady=(0, 24))

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", anchor="n")

        self.wordmark_label = ctk.CTkLabel(left, text="FrankenSorter", font=self.font_wordmark, anchor="w")
        self.wordmark_label.pack(anchor="w")

        self.tagline_canvas = ctk.CTkCanvas(left, height=26, width=220, highlightthickness=0, bd=0)
        self.tagline_canvas.pack(anchor="w", pady=(4, 0))
        self.draw_tagline()

        right = ctk.CTkFrame(header, fg_color="transparent")
        right.pack(side="right", anchor="n")

        self.appearance_label = ctk.CTkLabel(right, text=theme.spaced("APPEARANCE"), font=self.font_eyebrow)
        self.appearance_label.pack(anchor="e")

        toggle_row = ctk.CTkFrame(right, fg_color="transparent")
        toggle_row.pack(anchor="e", pady=(6, 0))

        self.mode_label = ctk.CTkLabel(toggle_row, text="DARK", font=self.font_mono_num, width=40, anchor="e")
        self.mode_label.pack(side="left", padx=(0, 8))

        self.appearance_switch = ctk.CTkSwitch(
            toggle_row, text="", width=44, switch_width=44, switch_height=22,
            command=self.on_toggle_theme,
        )
        self.appearance_switch.pack(side="left")
        self.appearance_switch.select()  # start in dark mode

    def draw_tagline(self):
        """the one brand flourish: a chartreuse band swiped under a single word.
        css does this with a background gradient; tk can't, so i just draw a
        rectangle behind the text on a canvas, same look, done once, on the hero."""
        c = self.tagline_canvas
        c.delete("all")
        palette = self.palette
        c.configure(bg=palette["bg"])
        f = self.font_tagline
        lead = "Local AI, "
        word = "sorted."
        c.create_text(0, 13, text=lead, anchor="w", fill=palette["ink_2"], font=f, tags="lead")
        lead_width = f.measure(lead)
        word_width = f.measure(word)
        c.configure(width=lead_width + word_width + 4)
        band_y = 20
        c.create_rectangle(
            lead_width, band_y, lead_width + word_width, band_y + 4,
            fill=palette["brand"], outline="",
        )
        c.create_text(lead_width, 13, text=word, anchor="w", fill=palette["ink"], font=f)

    def build_panel_row(self, parent):
        self.src_frame = ctk.CTkFrame(parent, corner_radius=0, border_width=1)
        self.src_frame.pack(fill="x", pady=(0, 10))
        self.src_eyebrow, self.src_value, self.btn_src = self.build_folder_panel(
            self.src_frame, theme.spaced("SOURCE"), "No folder selected", "Choose…", self.select_source
        )

        self.dest_frame = ctk.CTkFrame(parent, corner_radius=0, border_width=1)
        self.dest_frame.pack(fill="x", pady=(0, 20))
        self.dest_eyebrow, self.dest_value, self.btn_dest = self.build_folder_panel(
            self.dest_frame, theme.spaced("DESTINATION"), self.dest_folder, "Change…", self.select_dest
        )

    def build_folder_panel(self, frame, eyebrow_text, value_text, button_text, command):
        text_col = ctk.CTkFrame(frame, fg_color="transparent")
        text_col.pack(side="left", fill="x", expand=True, padx=20, pady=14)

        eyebrow = ctk.CTkLabel(text_col, text=eyebrow_text, font=self.font_eyebrow, anchor="w")
        eyebrow.pack(anchor="w")

        value = ctk.CTkLabel(text_col, text=value_text, font=self.font_body, anchor="w")
        value.pack(anchor="w", pady=(4, 0))

        button = ctk.CTkButton(
            frame, text=button_text, width=110, corner_radius=0, border_width=1,
            font=self.font_button, command=command,
        )
        button.pack(side="right", padx=20, pady=14)
        return eyebrow, value, button

    def build_options_row(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 16))

        self.preview_switch = ctk.CTkSwitch(
            row, text="Preview first, move nothing", font=self.font_body,
            switch_width=44, switch_height=22, command=self.on_toggle_preview,
        )
        self.preview_switch.pack(side="left")
        self.preview_switch.select()  # always starts on, moving files is opt-in

        self.btn_undo = ctk.CTkButton(
            row, text="Undo Last Sort", width=140, corner_radius=0, border_width=1,
            font=self.font_button, command=self.start_undo,
        )
        self.btn_undo.pack(side="right")

    def build_progress_row(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 5))

        self.progress = ctk.CTkProgressBar(row, height=4, corner_radius=0)
        self.progress.pack(side="left", fill="x", expand=True)
        self.progress.set(0)

        self.progress_pct = ctk.CTkLabel(row, text="0%", font=self.font_mono_num, width=44, anchor="e")
        self.progress_pct.pack(side="right", padx=(10, 0))

    def build_activity_panel(self, parent):
        self.activity_eyebrow = ctk.CTkLabel(parent, text=theme.spaced("ACTIVITY"), font=self.font_eyebrow, anchor="w")
        self.activity_eyebrow.pack(fill="x", pady=(15, 6))

        self.log_frame = ctk.CTkFrame(parent, corner_radius=0, border_width=1)
        self.log_frame.pack(fill="both", expand=True)

        self.log_display = ctk.CTkTextbox(
            self.log_frame, corner_radius=0, border_width=0, font=self.font_log, wrap="word",
        )
        self.log_display.pack(fill="both", expand=True, padx=1, pady=1)
        self.log_display.configure(state="disabled")

    def build_footer(self, parent):
        footer = ctk.CTkFrame(parent, fg_color="transparent")
        footer.pack(fill="x", pady=(18, 0))

        self.status_label = ctk.CTkLabel(footer, text="Checking local AI…", font=self.font_body, anchor="w")
        self.status_label.pack(side="left")

        self.btn_run = ctk.CTkButton(
            footer, text="Preview", width=120, corner_radius=0,
            command=self.start_process, state="disabled", font=self.font_button,
        )
        self.btn_run.pack(side="right")

        self.btn_apply = ctk.CTkButton(
            footer, text="Apply Plan", width=120, corner_radius=0, border_width=1,
            command=self.start_apply, state="disabled", font=self.font_button,
        )
        self.btn_apply.pack(side="right", padx=(0, 10))

        self.btn_stop = ctk.CTkButton(
            footer, text="Stop", width=100, corner_radius=0, border_width=1,
            command=self.request_stop, state="disabled", font=self.font_button,
        )
        self.btn_stop.pack(side="right", padx=(0, 10))

    # --- theming -------------------------------------------------------

    def on_toggle_theme(self):
        self.mode = "dark" if self.appearance_switch.get() else "light"
        self.mode_label.configure(text="DARK" if self.mode == "dark" else "LIGHT")
        self.apply_theme()

    def apply_theme(self):
        p = self.palette
        ctk.set_appearance_mode("Dark" if self.mode == "dark" else "Light")

        self.configure(fg_color=p["bg"])
        self.wordmark_label.configure(text_color=p["ink"])
        self.draw_tagline()

        self.appearance_label.configure(text_color=p["ink_3"])
        self.mode_label.configure(text_color=p["ink_3"])
        for switch in (self.appearance_switch, self.preview_switch):
            switch.configure(
                fg_color=p["surface_2"], progress_color=p["brand"],
                button_color=p["bg"], button_hover_color=p["surface"],
            )
        self.preview_switch.configure(text_color=p["ink_2"])

        for frame in (self.src_frame, self.dest_frame, self.log_frame):
            frame.configure(fg_color=p["surface"], border_color=p["rule"])

        for eyebrow in (self.src_eyebrow, self.dest_eyebrow, self.activity_eyebrow):
            eyebrow.configure(text_color=p["ink_3"])

        for value in (self.src_value, self.dest_value):
            value.configure(text_color=p["ink"])

        brand_hover = "#C8D62F"
        self.btn_run.configure(fg_color=p["brand"], text_color=p["brand_fg"], hover_color=brand_hover)

        for outline_btn in (self.btn_src, self.btn_dest, self.btn_stop, self.btn_apply, self.btn_undo):
            outline_btn.configure(
                fg_color="transparent", border_color=p["rule_2"], text_color=p["ink_2"],
                hover_color=p["surface_2"],
            )

        self.progress.configure(fg_color=p["surface_2"], progress_color=p["brand"])
        self.progress_pct.configure(text_color=p["ink_2"])

        self.log_display.configure(fg_color=p["surface"], text_color=p["ink_2"])

        self.status_label.configure(text_color=p[self.status_kind])

    # --- thread-safe ui updates ---
    # anything touching a widget has to run on the main thread. the worker
    # thread hands updates back with self.after(0, ...), poke the ui straight
    # from a sub-thread and it crashes on macos.

    def update_status(self, text, kind):
        def apply():
            self.status_kind = kind
            self.status_label.configure(text=text, text_color=self.palette[kind])
        self.after(0, apply)

    def update_progress(self, value):
        def apply():
            self.progress.set(value)
            self.progress_pct.configure(text=f"{round(value * 100)}%")
        self.after(0, apply)

    def log(self, message):
        self.after(0, self._append_log, message)

    def _append_log(self, message):
        self.log_display.configure(state="normal")
        self.log_display.insert("end", f"· {message}\n")
        self.log_display.see("end")
        self.log_display.configure(state="disabled")

    def refresh_buttons(self):
        """one place that decides what's clickable, from the state we're in."""
        def apply():
            busy = self.is_running
            state = lambda ok: "normal" if ok else "disabled"
            self.btn_run.configure(state=state(not busy and self.source_folder))
            self.btn_apply.configure(state=state(not busy and self.plan and self.plan["moves"]))
            self.btn_stop.configure(state=state(busy and not self.stop_requested))
            for widget in (self.btn_src, self.btn_dest, self.btn_undo, self.preview_switch):
                widget.configure(state=state(not busy))
        self.after(0, apply)

    # --- core logic ---

    def check_ai_connection(self):
        """on startup, make sure ollama is up and the model is actually pulled.
        the two most common 'why isn't it working' reasons, caught upfront."""
        try:
            model = core.load_config()["model"]
            names = [m.model for m in ollama.list().models]
            if any(n.startswith(model) for n in names):
                self.update_status(f"{model} ready", "pos")
            else:
                self.update_status(f"Run: ollama pull {model}", "neg")
        except core.SorterError as e:
            self.update_status("Config problem, see activity", "neg")
            self.log(str(e))
        except Exception:
            self.update_status("Local AI offline, start Ollama", "neg")

    def select_source(self):
        folder = ctk.filedialog.askdirectory(title="Choose the folder to sort")
        if folder:
            self.source_folder = folder
            self.src_value.configure(text=folder)
            self.plan = None
            self.refresh_buttons()
            self.log(f"Source set to {folder}")

    def select_dest(self):
        folder = ctk.filedialog.askdirectory(title="Choose where sorted files go")
        if folder:
            self.dest_folder = folder
            self.dest_value.configure(text=folder)
            self.plan = None
            self.refresh_buttons()
            self.log(f"Destination set to {folder}")

    def on_toggle_preview(self):
        self.btn_run.configure(text="Preview" if self.preview_switch.get() else "Sort Files")

    def request_stop(self):
        """flag the run to bail out, but only after the current file finishes,
        so we never interrupt a move half-done and lose a file."""
        if self.is_running:
            self.stop_requested = True
            self.btn_stop.configure(text="Stopping…", state="disabled")
            self.log("Stopping after the current file…")

    def start_job(self, job):
        """lock the ui and do the actual work off-thread so the window stays
        responsive. whatever happens in there, the buttons come back."""
        self.is_running = True
        self.stop_requested = False
        self.progress.set(0)
        self.progress_pct.configure(text="0%")
        self.btn_stop.configure(text="Stop")
        self.refresh_buttons()

        def run():
            try:
                job()
            except core.SorterError as e:
                self.log(str(e))
            except Exception as e:
                self.log(f"Something went wrong: {e}")
            finally:
                self.is_running = False
                self.refresh_buttons()

        Thread(target=run, daemon=True).start()

    def start_process(self):
        if not self.source_folder: return
        preview_only = bool(self.preview_switch.get())
        if not preview_only and not messagebox.askyesno(
            "Sort without a preview?",
            f"This moves files out of {self.source_folder} as soon as it's done reading them. You can undo it after.",
        ):
            return
        self.start_job(lambda: self.preview_job(then_apply=not preview_only))

    def start_apply(self):
        if not self.plan: return
        if messagebox.askyesno("Apply this plan?", f"Move {len(self.plan['moves'])} files into {self.plan['dest']}? You can undo it after."):
            self.start_job(self.apply_job)

    def start_undo(self):
        try:
            run = core.last_run()
        except core.SorterError as e:
            self.log(str(e))
            return
        if not run:
            self.log("Nothing to undo.")
            return
        count = sum(not m.get("undone") for m in run["moves"])
        if messagebox.askyesno("Undo last sort?", f"Put {count} files from {run['started']} back in {run['source']}?"):
            self.start_job(self.undo_job)

    # --- jobs, these run on the worker thread ---

    def preview_job(self, then_apply):
        self.plan = None
        plan = core.build_plan(
            self.source_folder, self.dest_folder, core.load_config(),
            log=self.log, progress=self.update_progress, should_stop=lambda: self.stop_requested,
        )
        if not plan["moves"]:
            self.log("Nothing to sort.")
            return
        core.write_json(core.LAST_PLAN_PATH, plan)
        self.plan = plan
        if then_apply and not self.stop_requested:
            self.apply_job()
            return
        self.log(f"The plan:\n\n{core.format_plan(plan)}\n")
        self.log(f"Saved to {core.LAST_PLAN_PATH}. Apply Plan does exactly this.")

    def apply_job(self):
        plan, self.plan = self.plan, None  # a plan's only good once
        moved, skipped = core.apply_plan(
            plan, log=self.log, progress=self.update_progress, should_stop=lambda: self.stop_requested,
        )
        self.log(f"Done. Moved {moved}, skipped {skipped}.")

    def undo_job(self):
        restored, failed = core.undo_last(log=self.log, progress=self.update_progress)
        self.log(f"Put back {restored} files." + (f" {failed} couldn't go back." if failed else ""))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        import cli
        sys.exit(cli.main())
    theme.init_fonts()
    ctk.set_appearance_mode("Dark")
    app = FrankenSorterApp()
    app.mainloop()
