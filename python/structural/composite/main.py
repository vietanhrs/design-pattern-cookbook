"""
Composite Pattern — File System & Organization Hierarchy
=========================================================
Intent: Compose objects into tree structures to represent part-whole hierarchies.
Clients treat individual objects and compositions of objects uniformly.

Real-world scenario: A file system where files and directories share a common
interface. Also demonstrated with an organization chart (employees and managers).

Pythonic notes:
- __len__, __iter__, __contains__ make composites feel native
- @property for computed values propagate through the tree
- Recursive generators using `yield from` for elegant tree traversal
- TypeAlias and | union types (Python 3.10+)
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterator


# ---------------------------------------------------------------------------
# File system composite
# ---------------------------------------------------------------------------

class FileSystemNode(abc.ABC):
    """Component: the common interface for files and directories."""

    def __init__(self, name: str, owner: str = "root") -> None:
        self.name = name
        self.owner = owner
        self.created_at = datetime.now()
        self._parent: Directory | None = None

    @property
    @abc.abstractmethod
    def size_bytes(self) -> int: ...

    @property
    @abc.abstractmethod
    def is_directory(self) -> bool: ...

    @property
    def path(self) -> str:
        if self._parent is None:
            return self.name
        parent_path = self._parent.path
        return f"{parent_path}/{self.name}" if parent_path != "/" else f"/{self.name}"

    @abc.abstractmethod
    def display(self, indent: int = 0) -> None: ...

    @abc.abstractmethod
    def find(self, name: str) -> list[FileSystemNode]: ...

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"


class File(FileSystemNode):
    """Leaf node: has no children."""

    def __init__(self, name: str, content: bytes = b"", owner: str = "root") -> None:
        super().__init__(name, owner)
        self._content = content
        self.mime_type = self._detect_mime()

    def _detect_mime(self) -> str:
        ext = self.name.rsplit(".", 1)[-1].lower() if "." in self.name else ""
        return {
            "py": "text/x-python",
            "txt": "text/plain",
            "json": "application/json",
            "png": "image/png",
            "pdf": "application/pdf",
        }.get(ext, "application/octet-stream")

    @property
    def size_bytes(self) -> int:
        return len(self._content)

    @property
    def is_directory(self) -> bool:
        return False

    def display(self, indent: int = 0) -> None:
        icon = "  " * indent + "📄 "
        size_str = _human_size(self.size_bytes)
        print(f"{icon}{self.name} ({size_str}, {self.mime_type})")

    def find(self, name: str) -> list[FileSystemNode]:
        return [self] if self.name == name else []


class Directory(FileSystemNode):
    """Composite node: contains files and other directories.

    Implements Python collection protocols so you can do:
      len(directory), node in directory, for node in directory
    """

    def __init__(self, name: str, owner: str = "root") -> None:
        super().__init__(name, owner)
        self._children: list[FileSystemNode] = []

    @property
    def size_bytes(self) -> int:
        # Recursive: total size of all descendants
        return sum(child.size_bytes for child in self._children)

    @property
    def is_directory(self) -> bool:
        return True

    def add(self, node: FileSystemNode) -> Directory:
        node._parent = self
        self._children.append(node)
        return self  # fluent

    def remove(self, node: FileSystemNode) -> bool:
        try:
            self._children.remove(node)
            node._parent = None
            return True
        except ValueError:
            return False

    def __len__(self) -> int:
        return len(self._children)

    def __iter__(self) -> Iterator[FileSystemNode]:
        return iter(self._children)

    def __contains__(self, item: object) -> bool:
        return item in self._children

    def walk(self) -> Iterator[FileSystemNode]:
        """Depth-first traversal using yield from."""
        for child in self._children:
            yield child
            if isinstance(child, Directory):
                yield from child.walk()

    def display(self, indent: int = 0) -> None:
        icon = "  " * indent + "📁 "
        size_str = _human_size(self.size_bytes)
        print(f"{icon}{self.name}/ ({len(self)} items, {size_str})")
        for child in self._children:
            child.display(indent + 1)

    def find(self, name: str) -> list[FileSystemNode]:
        results: list[FileSystemNode] = []
        if self.name == name:
            results.append(self)
        for child in self._children:
            results.extend(child.find(name))
        return results


def _human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size //= 1024
    return f"{size:.1f} TB"


# ---------------------------------------------------------------------------
# Organization hierarchy composite
# ---------------------------------------------------------------------------

@dataclass
class Employee:
    """Leaf in an org chart."""
    name: str
    title: str
    salary: float
    reports_to: str = ""

    def display(self, indent: int = 0) -> None:
        print(f"{'  ' * indent}👤 {self.name} ({self.title}) — ${self.salary:,.0f}/yr")

    def total_cost(self) -> float:
        return self.salary

    def headcount(self) -> int:
        return 1


@dataclass
class Department:
    """Composite in an org chart."""
    name: str
    head: Employee
    members: list[Employee | Department] = field(default_factory=list)

    def add_member(self, member: Employee | Department) -> Department:
        self.members.append(member)
        return self

    def total_cost(self) -> float:
        return self.head.salary + sum(m.total_cost() for m in self.members)

    def headcount(self) -> int:
        return 1 + sum(m.headcount() for m in self.members)

    def display(self, indent: int = 0) -> None:
        cost = self.total_cost()
        count = self.headcount()
        print(f"{'  ' * indent}🏢 {self.name} [{count} people, ${cost:,.0f}/yr total]")
        self.head.display(indent + 1)
        for member in self.members:
            member.display(indent + 1)


if __name__ == "__main__":
    print("=== Composite Pattern: File System & Organization Chart ===\n")

    # --- File System ---
    print("--- File System Tree ---\n")

    root = Directory("/")
    home = Directory("home")
    alice = Directory("alice")
    projects = Directory("projects")

    webapp = Directory("webapp")
    webapp.add(File("app.py", b"# Flask app\n" * 100, "alice"))
    webapp.add(File("requirements.txt", b"flask==3.0\npsycopg2==2.9\n", "alice"))
    webapp.add(File("README.md", b"# Web App\n" * 50, "alice"))

    data = Directory("data")
    data.add(File("users.json", b'[{"id":1}]' * 5000, "alice"))
    data.add(File("report.pdf", b"%PDF" + b"\x00" * 50000, "alice"))

    projects.add(webapp)
    projects.add(data)
    alice.add(projects)
    alice.add(File(".bashrc", b"export PATH=...\n" * 20, "alice"))
    home.add(alice)

    etc = Directory("etc")
    etc.add(File("nginx.conf", b"server { listen 80; }" * 10, "root"))
    etc.add(File("hosts", b"127.0.0.1 localhost\n", "root"))

    root.add(home)
    root.add(etc)

    root.display()

    print(f"\nTotal file system size: {_human_size(root.size_bytes)}")
    print(f"Files in /home/alice/projects: {len(projects)}")

    # Uniform treatment: size works the same on File and Directory
    for node in [webapp, data, File("test.txt", b"hello")]:
        print(f"  {type(node).__name__} size: {_human_size(node.size_bytes)}")

    # Find
    found = root.find("data")
    print(f"\nFound nodes named 'data': {found}")

    # Walk
    py_files = [n for n in root.walk() if isinstance(n, File) and n.name.endswith(".py")]
    print(f"Python files in tree: {[f.name for f in py_files]}")

    # --- Organization Chart ---
    print("\n--- Organization Chart ---\n")

    ceo = Employee("Sarah Chen", "CEO", 350_000)

    eng_vp = Employee("Marcus Thompson", "VP Engineering", 220_000)
    backend = Department("Backend Team", Employee("Priya Patel", "Engineering Manager", 160_000))
    backend.add_member(Employee("Dev 1", "Senior SWE", 140_000))
    backend.add_member(Employee("Dev 2", "SWE II", 120_000))
    backend.add_member(Employee("Dev 3", "SWE I", 100_000))

    frontend = Department("Frontend Team", Employee("James Liu", "Engineering Manager", 155_000))
    frontend.add_member(Employee("Dev 4", "Senior SWE", 135_000))
    frontend.add_member(Employee("Dev 5", "SWE II", 115_000))

    engineering = Department("Engineering", eng_vp)
    engineering.add_member(backend)
    engineering.add_member(frontend)

    sales_vp = Employee("Elena Rodriguez", "VP Sales", 200_000)
    sales = Department("Sales", sales_vp)
    sales.add_member(Employee("AE 1", "Account Executive", 90_000))
    sales.add_member(Employee("AE 2", "Account Executive", 90_000))

    company = Department("Acme Corp", ceo)
    company.add_member(engineering)
    company.add_member(sales)

    company.display()
    print(f"\nTotal headcount: {company.headcount()}")
    print(f"Total annual cost: ${company.total_cost():,.0f}")
    print(f"Engineering cost: ${engineering.total_cost():,.0f}")
