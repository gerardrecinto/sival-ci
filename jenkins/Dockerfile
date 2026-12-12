FROM jenkins/jenkins:lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 git curl && rm -rf /var/lib/apt/lists/*
USER jenkins
RUN jenkins-plugin-cli --plugins workflow-aggregator git configuration-as-code job-dsl
COPY --chown=jenkins:jenkins sival /opt/sival/sival
COPY --chown=jenkins:jenkins jenkins/Jenkinsfile /opt/sival/Jenkinsfile
COPY --chown=jenkins:jenkins jenkins/vars /opt/sival/lib/vars
COPY --chown=jenkins:jenkins jenkins/casc/jenkins.yaml /usr/share/jenkins/ref/casc/jenkins.yaml
# The library is served from a local git repo, the same way a real controller pulls it from Gerrit.
RUN cd /opt/sival/lib && git init -q -b main && git -c user.name=ci -c user.email=ci@example.invalid add . \
    && git -c user.name=ci -c user.email=ci@example.invalid commit -qm library
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/ref/casc/jenkins.yaml \
    JAVA_OPTS="-Djenkins.install.runSetupWizard=false -Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true -Dhudson.model.ParametersAction.keepUndefinedParameters=true" \
    PYTHONPATH=/opt/sival
