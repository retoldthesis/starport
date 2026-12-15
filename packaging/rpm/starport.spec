Name:           starport
Version:        0.1.0
Release:        1%{?dist}
Summary:        Instance-based mod launcher for Starbound and OpenStarbound
License:        MIT
URL:            https://github.com/retoldthesis/starport
Source0:        starport-%{version}.tar.gz
BuildArch:      noarch
Requires:       python3 >= 3.10
Requires:       python3-pyside6

%description
Starport manages separate instances of Starbound and OpenStarbound, each with
its own mods, saves and launch options. It can browse and download mods from
the Steam Workshop, Nexus Mods and GitHub, share modpacks, and find the mod
that crashes the game.

%prep
%autosetup -n starport-%{version}

%build

%install
install -d %{buildroot}%{_prefix}/lib/starport
cp -r starport %{buildroot}%{_prefix}/lib/starport/
find %{buildroot}%{_prefix}/lib/starport -name __pycache__ -prune -exec rm -rf {} +
install -Dm755 packaging/starport-launcher.sh %{buildroot}%{_bindir}/starport
install -Dm644 packaging/starport.desktop %{buildroot}%{_datadir}/applications/starport.desktop
install -Dm644 packaging/starport.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/starport.png

%files
%{_prefix}/lib/starport
%{_bindir}/starport
%{_datadir}/applications/starport.desktop
%{_datadir}/icons/hicolor/256x256/apps/starport.png

%changelog
* Tue Dec 15 2026 retoldthesis <174584043+retoldthesis@users.noreply.github.com> - 0.1.0-1
- First release
