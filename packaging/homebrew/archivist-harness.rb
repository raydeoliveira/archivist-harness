class ArchivistHarness < Formula
  desc "Evidence-first AI genealogy CLI and local stdio MCP server"
  homepage "https://github.com/raydeoliveira/archivist-harness"
  url "https://github.com/raydeoliveira/archivist-harness/releases/download/v0.3.8/archivist-harness-0.3.8.zip"
  sha256 "2f4835d314af0486b605414aed77d90c56fc18b773d30857ce7e58e4302ccb36"
  version "0.3.8"
  license "MIT"

  depends_on "python@3.12"

  def install
    libexec.install "archivist_harness", "tools", "config", "docs", "prompts", "START_HERE.md"
    doc.install "README.md", "LICENSE", "SECURITY.md", "CHANGELOG.md", "SKILL.md", "llms.txt"
    (bin/"archivist").write <<~EOS
      #!/bin/bash
      exec "#{Formula["python@3.12"].opt_bin}/python3.12" -B -c "import sys; sys.path.insert(0, '#{libexec}'); from archivist_harness.cli import main; raise SystemExit(main())" "$@"
    EOS
    (bin/"archivist-mcp").write <<~EOS
      #!/bin/bash
      exec "#{Formula["python@3.12"].opt_bin}/python3.12" -B "#{libexec}/tools/archivist_mcp.py" "$@"
    EOS
    chmod 0755, bin/"archivist"
    chmod 0755, bin/"archivist-mcp"
  end

  test do
    describe_json = shell_output("#{bin}/archivist --describe --json")
    assert_match "\"name\": \"archivist-harness\"", describe_json
    trap_out = shell_output("#{bin}/archivist traps MMV07")
    assert_match "MMV05", trap_out
    assert_match "# Start here", shell_output("#{bin}/archivist playbook start_here")
  end
end
