# Features

<!-- Gerado a partir de features.yml por `just docs`. Não edite à mão. -->

O que cada automação faz num Bluefin Dakota de fábrica e se vem ligada
até você escolher outra coisa com `just configure`. **Reverte**: desligar
desfaz na próxima execução; senão, desligar só para de gerenciar.

## Contas

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Contas adicionais | `users` | adds as contas de extra_users (local.yml do administrador), com definição de senha no primeiro login (accountsservice PasswordMode=1) e o shell padrão do useradd | system | ligada | não |

## Autenticação e YubiKey

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Trava do KeePassXC ao remover a YubiKey | `keepassxc-yubikey-lock` | adds uma regra udev e um script que trancam o KeePassXC de cada sessão aberta quando a YubiKey sai da porta USB | system | ligada | sim |

## Gerenciadores de senha

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Bitwarden | `bitwarden` | adds o Flatpak, a polkit action do desbloqueio biométrico e o agente SSH da sessão; modifies gcr-ssh-agent (mascarado) | system, user | desligada | não |
| Proton Pass CLI | `proton-pass` | adds pass-cli (Homebrew) e um serviço systemd --user que injeta as chaves SSH do cofre no agente ativo | system, user | desligada | sim |
| KeePassXC | `keepassxc` | adds o KeePassXC 2.8.0+ do jeito escolhido em seguida — Flatpak de sistema (Flathub), snap, AppImage oficial em /usr/local ou um distrobox Debian sid de cada usuário; trocar de método não remove o anterior (avisa) | system, user | ligada | não |
| KeePassXC-Browser nos navegadores Flatpak | `keepassxc-browser` | adds no Firefox, que chega ao host pelo xdg-native-messaging-proxy do Dakota, o manifesto de native messaging do host (se o KeePassXC não tiver gravado o dele) e um wrapper para o keepassxc-proxy da instalação encontrada; nos da família Chromium, o manifesto e um wrapper flatpak-spawn dentro do sandbox; modifies o override dos da família Chromium (talk-name org.freedesktop.Flatpak, retirado do Firefox) | user | ligada | sim |
| KeePassXC no login | `keepassxc-autostart` | adds ~/.config/autostart/org.keepassxc.KeePassXC.desktop | user | ligada | sim |

## Desktop

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Caps Lock via kanata | `capslock` | adds /etc/kanata/kanata.kbd e liga o kanata.service da imagem (toque = Esc, segurar = Ctrl, Shift+Caps Lock = Caps Lock) | system | ligada | sim |
| Contenção de enxurradas de gdm-session-worker | `gdm-worker-watchdog` | adds um serviço de sistema que mata o excesso de gdm-session-worker quando eles se acumulam e tiram o prompt de senha da tela de bloqueio, sem tocar nos líderes de sessão, e grava um diagnóstico de cada enxurrada em /var/log/gdm-worker-watchdog; na imagem dakota-inspiron-5490, que já traz o serviço, só remove a cópia local | system | ligada | sim |
| Atalhos no estilo Omarchy | `omarchy-keybindings` | modifies atalhos do GNOME para janelas, apps e utilitários (gsettings), escolhidos um a um em seguida (just configure-keybindings); desmarcar um atalho, ou desligar, devolve o que ele mudou ao original | user | desligada | sim |
| Web apps do Firefox (Taskbar Tabs) | `firefox-webapps` | adds YouTube, WhatsApp, Teams, Google Maps, Photos e Messages (firefox_webapps, por usuário em users/<login>.yml) como Taskbar Tabs do Firefox Flatpak, cada um com janela, ícone e lançador próprios e no seu container; modifies o registro de Taskbar Tabs do perfil padrão (só com o Firefox fechado) e, na fase de sistema, liga browser.taskbarTabs.enabled como padrão do Firefox Flatpak (extensão systemconfig; substitui o tmpfiles.d do Bluefin que a liga ao /usr, em /etc/tmpfiles.d/firefox-flatpak-systemconfig.conf) | system, user | ligada | sim |
| Dropbox no login | `dropbox-autostart` | adds ~/.config/autostart/com.dropbox.Client.desktop, se o Flatpak do Dropbox estiver instalado (o do Flathub não cria o próprio autostart, nem pela opção "Iniciar o Dropbox ao ligar o computador") | user | ligada | sim |

## Shell

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Readline estilo Fish | `bash-completion` | modifies ~/.inputrc (completion case-insensitive, busca no histórico pelas setas); desligada por padrão, porque o shell de login da imagem dakota-inspiron-5490 é o fish | user | desligada | não |
| ble.sh | `blesh` | adds o ble.sh em ~/.local, compilado com o make/gawk da imagem (syntax highlighting, autosuggestions); modifies ~/.bashrc; desligada por padrão, porque o shell de login da imagem dakota-inspiron-5490 é o fish | user | desligada | não |

## Editores e desenvolvimento

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| VSCode (snap) | `vscode` | adds o snap code (classic), pelo snapd da imagem | system | ligada | não |
| Emacs (snap) | `emacs` | adds o snap emacs (classic), AUCTeX, yasnippet, lsp-mode e o tema classic; modifies ~/.config/emacs/init.el (um bloco gerenciado) | system, user | ligada | não |
| Neovim + LazyVim | `neovim` | adds o Neovim (Homebrew), o starter do LazyVim (se ~/.config/nvim não existir), o extra de LaTeX e o gregorio.nvim | system, user | ligada | não |
| Zed com Podman | `zed` | adds o Zed (cask zed do Homebrew; remove o zed-linux do tap ublue-os, que não existe mais) e ~/.config/zed/settings.json com use_podman (só se o arquivo ainda não existir) | system, user | ligada | não |
| Consumo dos agentes de IA no painel (CodexBar) | `codexbar` | adds a CLI codexbar (tap steipete/tap do Homebrew) e a extensão CodexBar do GNOME Shell (release do GitHub, em /usr/local/share/gnome-shell/extensions), ligada para cada usuário; mostra as cotas de Claude, Gemini/Antigravity, Codex e outros com as credenciais que as CLIs deles já guardam | system, user | ligada | sim |

## Boot e hardware

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| systemd-boot sem menu | `systemd-boot` | modifies o loader.conf da ESP (timeout 0, console-mode keep, editor no); removes a variável EFI LoaderConfigTimeout | system | ligada | não |
| Impressora EPSON L4160 | `printer` | adds a fila CUPS driverless da L4160 como impressora padrão | system | desligada | não |

## Extras (opt-in)

| Feature | Tag | Efeito | Fases | Padrão | Reverte |
|---|---|---|---|---|---|
| Google Drive (rclone) | `rclone-gdrive` | adds rclone (Homebrew) e montagens do Google Drive (systemd --user) | system, user | desligada | não |

## Escolhas

Features com alternativas, escolhidas em `just configure` logo depois das features.

| Feature | Pergunta | Escolhas | Padrão | Variável |
|---|---|---|---|---|
| KeePassXC | Como instalar o KeePassXC? | `flatpak`: Flatpak de sistema (Flathub)<br>`snap`: snap (strict; pelo snapd da imagem)<br>`appimage`: AppImage oficial em /usr/local (atualizado a cada execução)<br>`distrobox`: distrobox Debian sid (keepassxc-full) de cada usuário | `flatpak` | `keepassxc_install_method` |
