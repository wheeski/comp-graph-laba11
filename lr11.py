import math
import tkinter as tk
from itertools import product
from tkinter import messagebox, ttk


MODEL_RADIUS = 1.5
EDGE_COLOR = "#7CFC00"
PIXELS_PER_UNIT = 160
SCREEN_DISTANCE = 4.0
MIN_RHO = SCREEN_DISTANCE + MODEL_RADIUS + 0.1


def platonic_solid(kind):

    vertices = list(product((-1.0, 1.0), repeat=3))
    if kind == "dodecahedron":
        golden = (1 + math.sqrt(5)) / 2
        for a, b in product((-1.0, 1.0), repeat=2):
            vertices.extend(((0, a / golden, b * golden),
                             (a / golden, b * golden, 0),
                             (b * golden, 0, a / golden)))
    elif kind != "cube":
        raise ValueError("Неизвестный вид тела")

    factor = MODEL_RADIUS / math.sqrt(3)
    vertices = [tuple(factor * c for c in point) for point in vertices]
    distances = [(math.dist(a, b), i, j)
                 for i, a in enumerate(vertices)
                 for j, b in enumerate(vertices) if i < j]
    edge_length = min(distance for distance, _, _ in distances)
    edges = [(i, j) for distance, i, j in distances
             if math.isclose(distance, edge_length, rel_tol=1e-9)]
    return vertices, edges


def view_matrix(rho, theta, phi):


    theta, phi = math.radians(theta), math.radians(phi)
    st, ct = math.sin(theta), math.cos(theta)
    sp, cp = math.sin(phi), math.cos(phi)
    return ((-st, -cp * ct, -sp * ct, 0),
            (ct, -cp * st, -sp * st, 0),
            (0, sp, -cp, 0),
            (0, 0, rho, 1))


def transform(point, matrix):
    homogeneous = (*point, 1)
    return tuple(sum(homogeneous[i] * matrix[i][j] for i in range(4))
                 for j in range(4))


def projection_matrix(central, distance):
    if central:

        return ((1, 0, 0, 0), (0, 1, 0, 0),
                (0, 0, 1, 1 / distance), (0, 0, 0, 0))

    return ((1, 0, 0, 0), (0, 1, 0, 0),
            (0, 0, 0, 0), (0, 0, 0, 1))


def project_vertices(vertices, rho, theta, phi, distance, central):
    view = view_matrix(rho, theta, phi)
    projection = projection_matrix(central, distance)
    result = []
    for vertex in vertices:
        eye = transform(vertex, view)
        if central and eye[2] <= 0:
            raise ValueError("Тело должно находиться перед наблюдателем")
        projected = transform(eye[:3], projection)
        if abs(projected[3]) < 1e-12:
            raise ValueError("Нельзя выполнить проецирование при W=0")
        result.append((projected[0] / projected[3], projected[1] / projected[3]))
    return result


def read_number(variable, name, low, high):
    try:
        number = float(variable.get().strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{name}: введите число") from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{name}: допустимо от {low:g} до {high:g}")
    return number


class ProjectionPanel:
    DEFAULTS = {"theta": "35", "phi": "65", "rho": "6"}
    CENTRAL = "Центральная"
    ORTHOGRAPHIC = "Ортогональная"

    def __init__(self, root, kind):
        self.root = root
        self.vertices, self.edges = platonic_solid(kind)
        self.fields = {key: tk.StringVar(value=value) for key, value in self.DEFAULTS.items()}
        self.projection = tk.StringVar(value=self.CENTRAL)
        self.show_vertices = tk.BooleanVar(value=True)
        self.show_labels = tk.BooleanVar(value=False)
        self.applied = None
        self.points = []
        self.sliders = {}
        self._ready = False
        self._updating = False

        toolbar = tk.Frame(root)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=10, pady=4)
        toolbar.columnconfigure(1, weight=1)
        parameters = tk.Frame(toolbar)
        parameters.grid(row=0, column=0, sticky="nw")
        self.field(parameters, 0, "Угол θ:", "theta", "−180…180°")
        self.field(parameters, 1, "Угол φ:", "phi", "0–180°")
        self.field(parameters, 2, "Расстояние ρ:", "rho", f"{MIN_RHO:g}–100")
        screen = tk.Frame(toolbar)
        screen.grid(row=0, column=1, sticky="n")
        tk.Label(screen, text="Проекция:").grid(row=0, column=0, sticky="w", pady=3)
        projection_choices = tk.Frame(screen)
        projection_choices.grid(row=0, column=1, columnspan=2, sticky="w", padx=5)
        for name in (self.CENTRAL, self.ORTHOGRAPHIC):
            tk.Radiobutton(projection_choices, text=name, value=name,
                           variable=self.projection, command=self.select_projection).pack(side=tk.LEFT)

        display = tk.Frame(toolbar)
        display.grid(row=0, column=2, sticky="ne")
        tk.Checkbutton(display, text="Показывать вершины", variable=self.show_vertices,
                       command=self.draw).pack(anchor=tk.W)
        tk.Checkbutton(display, text="Подписывать вершины", variable=self.show_labels,
                       command=self.draw).pack(anchor=tk.W)
        buttons = tk.Frame(toolbar)
        buttons.grid(row=1, column=1, pady=(5, 0))
        tk.Button(buttons, text="Сброс параметров", command=self.reset).pack(side=tk.LEFT, padx=3)
        self.status = tk.Label(toolbar, fg="#005a9c")
        self.status.grid(row=2, column=0, columnspan=3, pady=(4, 0))
        self.canvas = tk.Canvas(root, bg="white", highlightthickness=0, width=1000, height=650)
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self._ready = True
        self.live_update()

    def field(self, parent, row, label, name, limits):
        ranges = {"theta": (-180, 180, 1), "phi": (0, 180, 1),
                  "rho": (MIN_RHO, 100, .1)}
        low, high, step = ranges[name]
        self.field_labels = getattr(self, "field_labels", {})
        self.field_labels[name] = tk.Label(parent, text=label)
        self.field_labels[name].grid(row=row, column=0, sticky="w", pady=3)
        slider = tk.Scale(parent, from_=low, to=high, resolution=step,
                          orient=tk.HORIZONTAL, variable=self.fields[name],
                          length=220, command=lambda _: self.live_update())
        slider.grid(row=row, column=1, padx=5, sticky="w")
        self.sliders[name] = slider
        self.limit_labels = getattr(self, "limit_labels", {})
        self.limit_labels[name] = tk.Label(parent, text=limits)
        self.limit_labels[name].grid(row=row, column=2, sticky="w")

    def live_update(self):
        if not self._ready or self._updating:
            return
        self._updating = True
        try:
            self.apply()
            self.update_rho_visibility()
        except ValueError as error:
            self.restore_projection()
            self.status.configure(text=str(error))
        finally:
            self._updating = False

    def update_rho_visibility(self):
        central = self.projection.get() == self.CENTRAL
        for name in ("rho",):
            for widget in (self.field_labels[name], self.sliders[name], self.limit_labels[name]):
                if central:
                    widget.grid()
                else:
                    widget.grid_remove()

    def restore_projection(self):
        if self.applied is not None:
            central = self.applied[0]
            self.projection.set(self.CENTRAL if central else self.ORTHOGRAPHIC)
            self.update_rho_visibility()

    def select_projection(self):
        self.live_update()

    def apply(self):
        try:
            central = self.projection.get() == self.CENTRAL
            if self.projection.get() not in (self.CENTRAL, self.ORTHOGRAPHIC):
                raise ValueError("Выберите вид проекции")
            theta = read_number(self.fields["theta"], "Угол θ", -180, 180)
            phi = read_number(self.fields["phi"], "Угол φ", 0, 180)
            rho = read_number(self.fields["rho"], "Расстояние ρ", MIN_RHO, 100)
            distance = SCREEN_DISTANCE
            if central and distance >= rho - MODEL_RADIUS:
                raise ValueError("Экран должен находиться между глазом и телом: d < ρ − 1.5")
            points = project_vertices(self.vertices, rho, theta, phi, distance, central)
        except ValueError as error:
            self.restore_projection()
            messagebox.showerror("Ошибка ввода", str(error), parent=self.root)
            return False
        self.applied = central, PIXELS_PER_UNIT
        self.points = points
        name = self.CENTRAL if central else self.ORTHOGRAPHIC
        self.status.configure(text=f"{name} проекция. Вершин: {len(self.vertices)}; рёбер: {len(self.edges)}")
        self.draw()
        return True

    def reset(self):
        self._updating = True
        try:
            for name, value in self.DEFAULTS.items():
                self.fields[name].set(value)
            self.projection.set(self.CENTRAL)
        finally:
            self._updating = False
        self.live_update()

    def draw(self):
        if self.applied is None:
            return
        self.canvas.delete("all")
        _, scale = self.applied
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 2 or height < 2:
            return
        screen = [(width / 2 + scale * x, height / 2 - scale * y) for x, y in self.points]

        for a, b in self.edges:
            self.canvas.create_line(*screen[a], *screen[b], fill=EDGE_COLOR, width=2, tags="edge")
        if self.show_vertices.get():
            for x, y in screen:
                self.canvas.create_oval(x-3, y-3, x+3, y+3, fill="black", outline="black", tags="vertex")
        if self.show_labels.get():
            for i, (x, y) in enumerate(screen):
                self.canvas.create_text(x+9, y-10, text=f"P{i}", fill="black", tags="label")
        if any(x < 10 or y < 10 or x > width-10 or y > height-10 for x, y in screen):
            self.canvas.create_text(width / 2, 14, anchor="n", fill="gray",
                                    text="Часть каркаса выходит за поле. Увеличьте окно.", tags="hint")


def main():
    root = tk.Tk()
    root.title("Проективные преобразования — вариант 2")
    root.geometry("1280x900")
    root.minsize(1000, 650)
    notebook = ttk.Notebook(root)
    notebook.pack(fill=tk.BOTH, expand=True)
    for title, kind in (("Гексаэдр (куб)", "cube"), ("Додекаэдр", "dodecahedron")):
        frame = tk.Frame(notebook)
        notebook.add(frame, text=title)
        ProjectionPanel(frame, kind)
    root.mainloop()


if __name__ == "__main__":
    main()
