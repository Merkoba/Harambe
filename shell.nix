{pkgs ? import <nixpkgs> {}}:

pkgs.mkShell {
  buildInputs = [
    pkgs.python3
    pkgs.python3Packages.pip
    pkgs.python3Packages.virtualenv
    pkgs.ruff
    pkgs.mypy
    pkgs.pyright
    pkgs.libarchive
    pkgs.nodejs
  ];

  shellHook = ''
    export LD_LIBRARY_PATH="${pkgs.libarchive.lib}/lib:$LD_LIBRARY_PATH"

    cd server

    if [ ! -d "venv" ]; then
      python3 -m venv venv
    fi

    source venv/bin/activate
    pip install -r requirements.txt

    cd ..

    if [ ! -d "node_modules" ]; then
      npm install
    fi
  '';
}