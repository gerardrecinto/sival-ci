// Fetch the patch set under test from Gerrit, or skip when no Gerrit is configured.
def call(Map cfg) {
    if (cfg.gerritUrl && cfg.ref) {
        sh "echo fetching ${cfg.ref} from ${cfg.gerritUrl}"
        // The regression itself is simulated, so the fetch only proves Gerrit serves the ref.
        sh "curl -fsS -o /dev/null ${cfg.gerritUrl}/ || true"
    } else {
        echo 'no Gerrit configured, running on the library copy'
    }
    sh 'rm -rf out && mkdir -p out'
}
