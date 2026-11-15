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
            src = pkgs.fetchurl {
              url = "https://files.pythonhosted.org/packages/source/q/${pname}/${pname}-${version}.tar.gz";
              md5 = "e6cf6544041f33ed412d722ed9d7327e";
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
              hash = "sha256-3GiEvpFVjfB3wwEbn7DIfRCXy4/GUzsh8xAWGvdXOPA=";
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
          ]);
        in {
          default = pkgs.mkShell {
            packages = [
              pythonEnv
              pkgs.redis
              pkgs.libarchive
            ];
          };
        }
      );
    };
}