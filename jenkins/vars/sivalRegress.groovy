// Scripted-pipeline shared library step: run one regression for a Gerrit patch set.
// Usage in a Jenkinsfile:  sivalRegress(change: params.CHANGE, patchset: params.PATCHSET)
def call(Map cfg = [:]) {
    def boards = (cfg.boards ?: 4) as int
    def started = System.currentTimeMillis()
    def result = 'SUCCESS'
    try {
        stage('Checkout') {
            sivalFetch(cfg)
        }
        stage('Regress') {
            def branches = [:]
            for (int b = 0; b < boards; b++) {
                def board = b
                branches["board${board}"] = {
                    // a board that fails is retried inside the tool; the step only fails on a real failure
                    timeout(time: 5, unit: 'MINUTES') {
                        def rc = sh(returnStatus: true, script: "python3 -m sival regress --seed ${cfg.seed ?: 1} " +
                            "--boards 1 --first-board ${board} --retries 1 ${cfg.bad ? '--bad ' + cfg.bad : ''} --out out/board${board}")
                        if (rc != 0) { unstable("board${board} has failing tests") }
                    }
                }
            }
            parallel branches
            sh "python3 -m sival merge ${(0..<boards).collect { 'out/board' + it }.join(' ')} --out out/all"
        }
        stage('Classify') {
            sh "grep '^FAIL' out/all/regress.log > out/all/fails.log || true"
            sh "python3 -m sival classify out/all/regress.log | tee out/all/categories.json"
        }
        if (currentBuild.result == 'UNSTABLE') { result = 'FAILURE' }
    } catch (err) {
        result = 'FAILURE'
        echo "step failed: ${err}"
    } finally {
        stage('Report') {
            def secs = (System.currentTimeMillis() - started) / 1000.0
            sivalReport(cfg + [status: result, duration: secs])
        }
        archiveArtifacts artifacts: 'out/all/**', allowEmptyArchive: true
        currentBuild.result = result
    }
}
