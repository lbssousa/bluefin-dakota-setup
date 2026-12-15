# bluefin-dakota-setup

Automação (Ansible) do setup inicial de um
[Bluefin Dakota](https://docs.projectbluefin.io/dakota/) recém-instalado,
com um menu para escolher o que aplicar.

O Dakota é GNOME OS compilado com BuildStream e publicado como imagem
`bootc` sobre composefs-oci: **sem RPMs, sem `rpm-ostree`, sem
`authselect`**. Nada aqui mexe na imagem: só Flatpak, snap, Homebrew e
arquivos graváveis (`/etc`, `/usr/local` → `/var/usrlocal`, `~`).

Este repositório é o recorte Dakota do
[bluefin-initial-setup](https://github.com/lbssousa/bluefin-initial-setup)
(que também cobre o Bluefin clássico, sobre Fedora Atomic), reorganizado
como o [omarchy-setup](https://github.com/lbssousa/omarchy-setup): um
catálogo de features, duas fases (sistema e usuário) e `just configure`.

## Escolhendo o que aplicar

Tudo o que o repositório faz está em [`features.yml`](features.yml), o
catálogo, documentado em [docs/features.md](docs/features.md) (gerado a
partir dele): o que cada feature adiciona, modifica ou remove num Dakota de
fábrica, se vem ligada e se desligá-la desfaz o que ela fez.

```bash
just configure   # menu do gum: escolha as features; oferece aplicá-las
```

As escolhas ficam em `~/.config/bluefin-dakota-setup/features.yml`; o que
você nunca escolheu segue o padrão do catálogo. Cada usuário escolhe as
features da própria fase de usuário; a fase de sistema segue as do
administrador.

Algumas features têm alternativas, perguntadas logo depois das features
(tabela *Escolhas* em [docs/features.md](docs/features.md)). Hoje, só o
**KeePassXC** (2.8.0 ou posterior), que pode vir como:

| Escolha | Onde | Notas |
|---|---|---|
| `flatpak` (padrão) | Flatpak de sistema, do Flathub | um para todos os usuários |
| `snap` | snap `keepassxc` (strict) | pelo snapd da imagem |
| `appimage` | AppImage oficial em `/usr/local/opt/keepassxc`, links em `/usr/local/bin`, polkit action do Quick Unlock em `/usr/local/share/polkit-1/actions` | conferido pelo `.DIGEST`; atualizado para a release nova a cada `just system` |
| `distrobox` | container `keepassxc` (Debian sid, `keepassxc-full`) de cada usuário, exportado para `~/.local` | a menor imagem que já traz o 2.8.0 e passa pelo init do distrobox; atualize com `distrobox upgrade keepassxc` |

A trava da YubiKey, o KeePassXC-Browser, o autostart e o atalho
`Super+Shift+/` usam o que estiver instalado (primeiro o método escolhido).
Trocar de método não remove a instalação anterior: a execução avisa e mostra
o comando para removê-la. Cada método guarda as configurações do KeePassXC
num lugar diferente (as bases `.kdbx` ficam onde estão).

## Web apps do Firefox

A feature `firefox-webapps` recria os web apps do Omarchy (YouTube,
WhatsApp, Microsoft Teams, Google Maps, Google Photos e Google Messages)
como **Taskbar Tabs** do Firefox Flatpak: cada site com janela, ícone e
lançador próprios, aberto no container que a extensão do site usa
(Google, Facebook, Microsoft). Como no
[omarchy-setup](https://github.com/lbssousa/omarchy-setup) e no
[nix-config-noctalia](https://github.com/lbssousa/nix-config-noctalia), o
registro vai direto para o perfil padrão (sem o diálogo do portal para cada
site), e as Taskbar Tabs, desligadas por padrão no Linux, são ligadas pela
fase de sistema. A lista fica em `firefox_webapps`
([group_vars/all/main.yml](group_vars/all/main.yml)) e cada pessoa pode
trocá-la no seu `users/<login>.yml`.

O Firefox precisa estar **fechado** para o registro ser gravado (ele o
guarda em memória): a execução pede para fechá-lo e, se ele continuar
aberto, deixa o registro para a próxima vez. Os containers são criados
pelas extensões na primeira vez que o Firefox abre; até lá o web app abre
sem container, e a próxima execução corrige.

## Duas fases

Cada automação se divide numa **fase de sistema** (`/etc`, PAM, udev,
serviços de sistema, Flatpaks de sistema, snaps, fórmulas do Homebrew,
contas — rodada por um administrador) e numa **fase de usuário** (o
`~/.config`, os serviços da sessão, o dconf de cada pessoa — rodada por
cada usuário, como ele mesmo, na própria sessão). `just check` garante a
fronteira: nada na fase de usuário vira root ou instala software (a exceção
é o container distrobox rootless do KeePassXC, que é da pessoa), nada na de
sistema fala com uma sessão de usuário.

O Homebrew do Dakota pertence ao primeiro usuário (o administrador) e não
se divide entre contas: as fórmulas (Neovim, rclone, pass-cli, codexbar) e o
cask do Zed entram na fase de sistema, rodando como esse administrador, e
ficam no PATH de todo mundo.

## Pré-requisitos

- Um Bluefin Dakota com sessão GNOME.
- `run0` (systemd) e, para a fase de sistema, um usuário no grupo `wheel`
  que seja o dono do Homebrew (`/home/linuxbrew`).
- `just`, `gum`, o snapd (VSCode, Emacs e o KeePassXC em snap) e o
  Homebrew, que vêm na imagem. O `ansible` e a collection `community.general`
  são instalados pelo `just` quando faltam (e o `gum`, se faltar).

### Privilégio: run0 --empower

A fase de sistema roda o `ansible-playbook` por
[`run-empowered.sh`](run-empowered.sh), sob `run0 --empower`: o playbook
continua sendo você (mesmo `$HOME`), mas com todas as capabilities e o
grupo `empower`, para o qual a regra polkit de fábrica do systemd libera
qualquer ação. Você autentica **uma vez**, no diálogo do polkit do GNOME
(digital, YubiKey ou senha), e o `run0` de cada task `become: true` passa
sem perguntar de novo. Nada persiste: nenhuma regra polkit de root sem
senha é instalada. Enquanto ela roda, outros processos seus têm poder sobre
o processo empowered (run0(1)) — não rode com software não confiável na
sessão. Se a autenticação do polkit estiver quebrada (ex.: um problema no
pam_u2f), `EMPOWER_WITH=sudo just system` escala cada task pelo sudo.

## Uso

Como administrador, na sua conta:

```bash
git clone https://github.com/lbssousa/bluefin-dakota-setup.git
cd bluefin-dakota-setup
just setup       # o menu na primeira vez, depois a fase de sistema e a sua de usuário
```

Depois:

```bash
just configure            # mudar as escolhas (e aplicá-las)
just configure-keybindings  # só os atalhos no estilo Omarchy, um a um
just setup                # fase de sistema e depois a sua de usuário
just system | just user   # só uma fase
just apply capslock zed   # só estas features, agora (mesmo desligadas)
just users                # criar as contas de extra_users
```

Com `just apply`, uma feature desligada que sabe reverter é desfeita de novo
no próximo `just setup`; para mantê-la, ligue-a em `just configure`.

Dados pessoais ficam fora do repositório, em
`~/.config/bluefin-dakota-setup/local.yml` (modelo:
[users/local.example.yml](users/local.example.yml)): a conta Google do
rclone e, do administrador, as contas adicionais (`extra_users`, login e
nome completo). Configurações por usuário que podem ir para o git ficam em
`users/<login>.yml` ([users/README.md](users/README.md)).

Os demais usuários entram pelo GDM (definem a senha no primeiro login),
clonam o repositório e rodam a própria parte:

```bash
just user
```

`just check` confere a sintaxe, a fronteira entre as fases, o catálogo
contra as tags das plays e se o docs/features.md está em dia (`just docs`
o regera). Os playbooks são idempotentes — rodar de novo é seguro.

## O que muda em relação ao bluefin-initial-setup

- Só o Dakota: ficaram de fora o PAM via `authselect` (`playbooks/yubikey.yml`
  de lá), o tap `ublue-os` do Homebrew (o Zed vem do cask `zed` do Homebrew
  principal; o `zed-linux` do tap não existe mais), o
  submódulo `bluefin-distrobox-libfprint` (Fedora) e o TeX Live/LilyPond em
  `/opt` (já desabilitado lá; hoje vêm do container
  [distrobox-typesetting](https://github.com/lbssousa/distrobox-typesetting)).
- Em vez de `site-dakota.yml` + tags `never` + `uninstall.yml`: o catálogo,
  as fases e, nas features com **revert**, a reversão ao desligar (Caps Lock,
  contenção de workers do GDM, trava do KeePassXC, KeePassXC-Browser e
  autostart, Proton Pass, ssh-askpass, atalhos no estilo Omarchy, web apps
  do Firefox, autostart do Dropbox, libfprint, pcscd).
- O libfprint goodix538d não é mais compilado aqui: vem nas imagens do
  Dakota. A play `libfprint` só remove o que instalações antigas deixaram em
  `/usr/local`.
- O kanata vem na imagem do Dakota, com o próprio `kanata.service` (sem
  root): a feature `capslock` só grava a configuração, que é da máquina, em
  `/etc/kanata/kanata.kbd` (não mais o `~/.config/kanata/kanata.kbd` do
  administrador), e liga o serviço. A fórmula do Homebrew e a unidade
  própria de versões anteriores são removidas na primeira execução.
- O KeePassXC-Browser no Firefox Flatpak usa o `xdg-native-messaging-proxy`
  que o Dakota traz: vale o manifesto do host, em
  `~/.mozilla/native-messaging-hosts` (o do próprio KeePassXC, se você marcou
  o Firefox em Integração com navegador; senão, um da feature). A ponte de
  antes, dentro do sandbox, sai do Firefox na próxima execução, com o
  talk-name `org.freedesktop.Flatpak`; os navegadores da família Chromium
  continuam com ela.
- A feature `ssh-askpass` não configura mais nada: o Dakota não traz um
  `ssh-askpass` que sirva sozinho, e o `gcr-ssh-agent` da imagem
  dakota-inspiron-5490 já pede o PIN e o toque da chave FIDO2. Ela só
  remove o `~/.config/environment.d/30-ssh-askpass.conf` de versões antigas
  (como a `libfprint`).
- O ble.sh é compilado com o `make`/`gawk` da imagem, sem o Homebrew; ele e
  o Readline estilo Fish (`bash-completion`) vêm desligados por padrão,
  porque o shell de login da imagem dakota-inspiron-5490 é o fish.
- As contas de `extra_users` ficam com o shell padrão do `useradd` (fish na
  imagem dakota-inspiron-5490), a não ser que a entrada defina `shell`.
- A trava do KeePassXC tranca as bases de **toda** sessão aberta, não só a de
  quem rodou o Ansible.
- O e-mail do rclone e as contas adicionais saíram do repositório para o
  `local.yml`.
- Migrações automáticas: o
  `bluefin-initial-setup.el` do Emacs e o backup dconf dos atalhos do Omarchy
  (restaurado; os atalhos são escolhidos de novo, um a um) são trocados
  pelos novos na primeira execução.

## Chave de segurança (YubiKey): receitas `ujust` da imagem

O pam_u2f e a chave GPG do cartão não são mais configurados aqui: a imagem
[dakota-inspiron-5490](https://github.com/lbssousa/dakota-inspiron-5490)
traz receitas interativas para isso, `ujust security-key-*`, que servem
para qualquer chave FIDO2 / OpenPGP (YubiKey, Nitrokey, …) e que cada
pessoa roda quando quiser, com a chave na mão.

| Antes (feature) | Agora |
|---|---|
| `yubikey-pam`, fase de sistema: pam_u2f no `system-auth` e drop-in do `polkit-agent-helper` | `ujust security-key-u2f enable` |
| `yubikey-pam`, fase de usuário: registro em `~/.config/Yubico/u2f_keys` | `ujust security-key-u2f register` |
| `gpg-yubikey`: chave pública do cartão no keyring, assinatura no git | `ujust security-key-gpg import` |

As receitas também removem chaves, ligam o PIN junto com o toque
(`pin-on`/`pin-off`), desligam o pam_u2f (`disable`) e copiam as chaves SSH
residentes (`ujust security-key-ssh`). Numa máquina onde estas features já
rodaram, nada precisa ser desfeito: o `enable` encontra a linha do pam_u2f
e só renomeia o drop-in do polkit que elas deixaram
(`polkit-agent-helper@.service.d/yubikey-u2f.conf`, agora
`security-key-u2f.conf`; o nome antigo continua valendo até lá), e o
`disable` remove o drop-in com qualquer dos dois nomes e reconhece os
marcadores `# BEGIN/END yubikey pam_u2f` que elas deixaram. Escolhas antigas dessas
features em `~/.config/bluefin-dakota-setup/features.yml` são ignoradas.

O pcscd também não é mais configurado aqui. A YubiKey sumia para o GnuPG
porque o OpenSC, registrado como módulo global do p11-kit, deixava um
daemon do desktop abrir o cartão antes do `scdaemon`, que precisa dele
exclusivo; a imagem corrige isso com o seu próprio `opensc.module`. O
drop-in `udevadm settle` e a regra udev que reiniciava o pcscd a cada
conexão da chave só escondiam o sintoma, e a feature `yubikey-pcscd` agora
só os remove de instalações antigas (como a `libfprint`).

## Estrutura

| Arquivo/Diretório | Papel |
|---|---|
| `features.yml` | O catálogo: features, padrões, o que cada uma faz |
| `docs/features.md` | O catálogo como documento (`just docs`) |
| `scripts/configure.sh` | O menu do gum (`just configure`) |
| `scripts/features.py` | Resolve o catálogo com as suas escolhas; confere-o (`just check`); gera a doc |
| `scripts/run-phase.sh` | Roda uma fase: a de sistema só para `wheel`, sob `run-empowered.sh`; a de usuário só como o usuário; passa `users/$USER.yml`, `local.yml`, a seleção resolvida e as tags dela |
| `scripts/check-phases.sh` | Falha quando uma play de usuário vira root ou instala software, ou uma de sistema fala com uma sessão de usuário |
| `scripts/python` | O Python com PyYAML (o do sistema ou o do ansible do Homebrew) |
| `run-empowered.sh` | Roda o ansible-playbook sob `run0 --empower` (veja *Privilégio*) |
| `site.yml`, `system.yml`, `user.yml` | As duas fases; as plays da de sistema; as da de usuário. Cada play tem a tag do id da sua feature |
| `playbooks/system/`, `playbooks/user/` | Um arquivo por feature (ou algumas bem próximas), na sua fase |
| `playbooks/tasks/` | Tasks compartilhadas (handlers da fase de usuário, detecção do KeePassXC) |
| `playbooks/files/`, `playbooks/templates/` | Arquivos estáticos e templates Jinja2 |
| `group_vars/all/main.yml` | Variáveis de todas as automações |
| `group_vars/all/target.yml` | `target_user`/`target_home`: a conta que a execução configura |
| `users/` | Configurações por usuário e o modelo do `local.yml` |
| `docs/omarchy-keybindings.md` | Atalhos do GNOME × Omarchy e a estratégia da feature `omarchy-keybindings` |
| `requirements.yml` | Collections do Ansible |
| `Justfile` | `just configure`, `setup`, `system`, `user`, `apply`, `check`, ... |

**Nada aqui foi validado em hardware Dakota de ponta a ponta nesta
reorganização**: as plays vêm das do bluefin-initial-setup, já usadas no
Dakota, mas o Dakota ainda é alpha. Trate as features novas de reversão como
ponto de partida a testar.

## Créditos

- Bitwarden (agente SSH + polkit biométrico) e YubiKey: de
  [lbssousa/dotfiles](https://github.com/lbssousa/dotfiles).
- Fila da EPSON L4160, Caps Lock via kanata e trava do KeePassXC: de
  [lbssousa/nix-config](https://github.com/lbssousa/nix-config).
- libfprint goodix538d: de
  [lbssousa/bluefin-distrobox-libfprint](https://github.com/lbssousa/bluefin-distrobox-libfprint).
- Catálogo de features, fases, menu, `run-empowered.sh` e configuração do
  Emacs: de [lbssousa/omarchy-setup](https://github.com/lbssousa/omarchy-setup).
