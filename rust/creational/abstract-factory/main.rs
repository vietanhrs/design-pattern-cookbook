// Abstract Factory Pattern — Cross-Platform UI Component Framework
//
// Problem: Build a UI framework that creates families of related widgets
// (buttons, checkboxes, text fields) that must be visually consistent
// within a theme, without coupling client code to specific widget classes.
//
// Rust angle: Trait objects (Box<dyn Trait>) replace abstract classes.
// Factory methods return owned trait objects, transferring ownership cleanly.

// ── Product traits ──────────────────────────────────────────────────────────

trait Button {
    fn render(&self);
    fn on_click(&self, handler: &str);
    fn label(&self) -> &str;
}

trait Checkbox {
    fn render(&self);
    fn toggle(&mut self);
    fn is_checked(&self) -> bool;
}

trait TextInput {
    fn render(&self);
    fn set_placeholder(&mut self, text: &str);
    fn value(&self) -> &str;
}

// ── Abstract Factory trait ───────────────────────────────────────────────────
// Each factory creates a family of products that belong together.
// Returning Box<dyn Trait> gives owned heap-allocated trait objects —
// the caller doesn't need to know the concrete type.

trait UiFactory {
    fn create_button(&self, label: &str) -> Box<dyn Button>;
    fn create_checkbox(&self, initial: bool) -> Box<dyn Checkbox>;
    fn create_text_input(&self, placeholder: &str) -> Box<dyn TextInput>;
    fn theme_name(&self) -> &str;
}

// ── macOS Family ─────────────────────────────────────────────────────────────

struct MacButton { label: String }
struct MacCheckbox { checked: bool }
struct MacTextInput { placeholder: String, value: String }

impl Button for MacButton {
    fn render(&self) {
        println!("[macOS] Rounded button: «{}»  ⌘", self.label);
    }
    fn on_click(&self, handler: &str) {
        println!("[macOS] NSButton action bound to '{}'", handler);
    }
    fn label(&self) -> &str { &self.label }
}

impl Checkbox for MacCheckbox {
    fn render(&self) {
        let mark = if self.checked { "✓" } else { " " };
        println!("[macOS] NSButton checkbox [{}]", mark);
    }
    fn toggle(&mut self) { self.checked = !self.checked; }
    fn is_checked(&self) -> bool { self.checked }
}

impl TextInput for MacTextInput {
    fn render(&self) {
        let display = if self.value.is_empty() { &self.placeholder } else { &self.value };
        println!("[macOS] NSTextField: «{}»", display);
    }
    fn set_placeholder(&mut self, text: &str) { self.placeholder = text.to_string(); }
    fn value(&self) -> &str { &self.value }
}

struct MacOsFactory;

impl UiFactory for MacOsFactory {
    fn create_button(&self, label: &str) -> Box<dyn Button> {
        Box::new(MacButton { label: label.to_string() })
    }
    fn create_checkbox(&self, initial: bool) -> Box<dyn Checkbox> {
        Box::new(MacCheckbox { checked: initial })
    }
    fn create_text_input(&self, placeholder: &str) -> Box<dyn TextInput> {
        Box::new(MacTextInput { placeholder: placeholder.to_string(), value: String::new() })
    }
    fn theme_name(&self) -> &str { "macOS Aqua" }
}

// ── Windows Family ───────────────────────────────────────────────────────────

struct WinButton { label: String }
struct WinCheckbox { checked: bool }
struct WinTextInput { placeholder: String, value: String }

impl Button for WinButton {
    fn render(&self) {
        println!("[Windows] Flat button: [ {} ]", self.label);
    }
    fn on_click(&self, handler: &str) {
        println!("[Windows] WM_COMMAND dispatched to '{}'", handler);
    }
    fn label(&self) -> &str { &self.label }
}

impl Checkbox for WinCheckbox {
    fn render(&self) {
        let mark = if self.checked { "X" } else { " " };
        println!("[Windows] CheckBox [{}]", mark);
    }
    fn toggle(&mut self) { self.checked = !self.checked; }
    fn is_checked(&self) -> bool { self.checked }
}

impl TextInput for WinTextInput {
    fn render(&self) {
        let display = if self.value.is_empty() { &self.placeholder } else { &self.value };
        println!("[Windows] Edit: |{}|", display);
    }
    fn set_placeholder(&mut self, text: &str) { self.placeholder = text.to_string(); }
    fn value(&self) -> &str { &self.value }
}

struct WindowsFactory;

impl UiFactory for WindowsFactory {
    fn create_button(&self, label: &str) -> Box<dyn Button> {
        Box::new(WinButton { label: label.to_string() })
    }
    fn create_checkbox(&self, initial: bool) -> Box<dyn Checkbox> {
        Box::new(WinCheckbox { checked: initial })
    }
    fn create_text_input(&self, placeholder: &str) -> Box<dyn TextInput> {
        Box::new(WinTextInput { placeholder: placeholder.to_string(), value: String::new() })
    }
    fn theme_name(&self) -> &str { "Windows Fluent" }
}

// ── Terminal Family (bonus: headless/CLI) ────────────────────────────────────

struct TermButton { label: String }
struct TermCheckbox { checked: bool }
struct TermTextInput { placeholder: String, value: String }

impl Button for TermButton {
    fn render(&self) {
        println!("[Term]  <{}>", self.label);
    }
    fn on_click(&self, handler: &str) {
        println!("[Term]  stdin event -> '{}'", handler);
    }
    fn label(&self) -> &str { &self.label }
}

impl Checkbox for TermCheckbox {
    fn render(&self) {
        let mark = if self.checked { "*" } else { "o" };
        println!("[Term]  ({}) checkbox", mark);
    }
    fn toggle(&mut self) { self.checked = !self.checked; }
    fn is_checked(&self) -> bool { self.checked }
}

impl TextInput for TermTextInput {
    fn render(&self) {
        let display = if self.value.is_empty() { &self.placeholder } else { &self.value };
        println!("[Term]  > {}_", display);
    }
    fn set_placeholder(&mut self, text: &str) { self.placeholder = text.to_string(); }
    fn value(&self) -> &str { &self.value }
}

struct TerminalFactory;

impl UiFactory for TerminalFactory {
    fn create_button(&self, label: &str) -> Box<dyn Button> {
        Box::new(TermButton { label: label.to_string() })
    }
    fn create_checkbox(&self, initial: bool) -> Box<dyn Checkbox> {
        Box::new(TermCheckbox { checked: initial })
    }
    fn create_text_input(&self, placeholder: &str) -> Box<dyn TextInput> {
        Box::new(TermTextInput { placeholder: placeholder.to_string(), value: String::new() })
    }
    fn theme_name(&self) -> &str { "Terminal ASCII" }
}

// ── Client code ──────────────────────────────────────────────────────────────
// Accepts any factory via &dyn UiFactory — it never knows the concrete type.
// This is the key benefit: same client code renders on any platform.

fn render_login_form(factory: &dyn UiFactory) {
    println!("\n=== Login Form ({}) ===", factory.theme_name());

    let username_input = factory.create_text_input("Enter username");
    let password_input = factory.create_text_input("Enter password");
    let remember_me   = factory.create_checkbox(false);
    let login_button  = factory.create_button("Sign In");
    let cancel_button = factory.create_button("Cancel");

    username_input.render();
    password_input.render();
    remember_me.render();
    login_button.render();
    cancel_button.render();
    login_button.on_click("handle_login");
}

// Factory selector — in a real app this might read from config or env
fn create_factory(platform: &str) -> Box<dyn UiFactory> {
    match platform {
        "macos"   => Box::new(MacOsFactory),
        "windows" => Box::new(WindowsFactory),
        _         => Box::new(TerminalFactory),
    }
}

fn main() {
    let platforms = ["macos", "windows", "terminal"];

    for platform in &platforms {
        // Box<dyn UiFactory> — ownership of the factory object is held here.
        // We borrow it as &dyn UiFactory when passing to client code.
        let factory = create_factory(platform);
        render_login_form(factory.as_ref());
    }

    println!("\n--- Demonstrating mutable checkbox toggling ---");
    let factory = create_factory("macos");
    let mut cb = factory.create_checkbox(false);
    cb.render();
    cb.toggle();
    cb.render();
}
