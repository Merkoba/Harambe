{
  description = "Python Flask environment";

  inputs = {
nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = {self, nixpkgs}:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
    in {
      devShells = forAllSystems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          python = pkgs.python3;

          # Custom derivation for 'q' (not in nixpkgs)
          q-pkg = python.pkgs.buildPythonPackage rec {
            pname = "q";
            version = "2.7";
            pyproject = true;
            build-system = [python.pkgs.setuptools];
            src = python.pkgs.fetchPypi {
              inherit pname version;
              sha256 = "8e0b792f6658ab9e1133b5ea17af1b530530e60124cf9743bc0fa051b8c64f4e";
            };
            doCheck = false;
          };

          # Custom derivation for 'ulid-py' (nixpkgs only has 'python-ulid')
          ulid-py = python.pkgs.buildPythonPackage rec {
            pname = "ulid-py";
            version = "1.1.0";
            pyproject = true;
            build-system = [python.pkgs.setuptools];
            src = python.pkgs.fetchPypi {
              inherit pname version;
              hash = "sha256-3GiEvpFVjfB3wwEbn7DIfRCXy4/GU0sR8xAWGv1XOPA=";
            };
            doCheck = false;
          };

          pythonEnv = python.withPackages (ps: [
            q-pkg
            ulid-py
            ps.flask
            ps.flask-cors
            ps.flask-limiter
            ps.gunicorn
            ps.redis
            ps.watchdog
            ps.requests
            ps.libarchive-c
            ps.captcha
            ps.pyotp
            ps.segno
            ps.ruff
            ps.mypy
            ps.pytest
          ]);
        in {
          default = pkgs.mkShell {
            packages = [
              pythonEnv
              pkgs.redis
              pkgs.libarchive
              pkgs.nodejs
              pkgs.pyright
              pkgs.jq
            ];
          };
        }
      );
    };
}