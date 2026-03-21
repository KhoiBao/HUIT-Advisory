{
  description = "Flask Chatbot RAG";
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };
  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        python = pkgs.python312;
      in
      {
        devShells.default = pkgs.mkShell {
          buildInputs = [
            python
            pkgs.python312Packages.pip
            pkgs.python312Packages.virtualenv
            pkgs.stdenv.cc.cc.lib
            pkgs.zlib
            pkgs.libffi
            pkgs.openssl
          ];
          shellHook = ''
            echo "Python env ready: $(python --version)"

            # Tạo venv nếu chưa có
            if [ ! -d ".venv" ]; then
              echo "Creating virtualenv..."
              python -m venv .venv
            fi

            source .venv/bin/activate

            # Cài requirements nếu chưa cài
            if [ ! -f ".venv/.installed" ]; then
              echo "Installing requirements..."
              pip install -r requirements.txt && touch .venv/.installed
            fi

            export LD_LIBRARY_PATH=${pkgs.stdenv.cc.cc.lib}/lib:${pkgs.zlib}/lib:$LD_LIBRARY_PATH
          '';
        };
      });
}
