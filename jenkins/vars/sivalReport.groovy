// Post the result: event to Kafka, vote on Gerrit. Each is best effort, a failed
// report must never hide the build result.
def call(Map cfg) {
    def db = cfg.kafkaUrl ? "--kafka ${cfg.kafkaUrl}" : ''
    sh(returnStatus: true, script: "python3 -m sival ingest out/all --change ${cfg.change ?: 0} --patchset ${cfg.patchset ?: 1} " +
        "--build ${env.BUILD_NUMBER} --job ${env.JOB_NAME} --duration ${cfg.duration} ${db} --db out/all/build.db")
    if (cfg.gerritUrl && cfg.change) {
        def score = cfg.status == 'SUCCESS' ? 1 : -1
        withEnv(["GERRIT_PASSWORD=${cfg.gerritPassword ?: ''}"]) {
            sh(returnStatus: true, script: "python3 -m sival gerrit vote --url ${cfg.gerritUrl} --user ${cfg.gerritUser} " +
                "--change ${cfg.change} --revision current --score ${score} " +
                "--message 'Jenkins ${env.JOB_NAME} #${env.BUILD_NUMBER}: ${cfg.status}'")
        }
    }
}
