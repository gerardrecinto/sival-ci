# A build agent for the regression farm: packages, a service user, a
# workspace, and the agent service. Everything comes from pillar so the same
# state serves a lab agent and a cloud agent.
{% set agent = pillar.get('jenkins_agent', {}) %}
{% set home = agent.get('home', '/srv/jenkins') %}

jenkins-agent-packages:
  pkg.installed:
    - pkgs:
      - openjdk-17-jre-headless
      - git
      - python3
      - rsync

jenkins-agent-user:
  user.present:
    - name: {{ agent.get('user', 'jenkins') }}
    - home: {{ home }}
    - shell: /bin/bash
    - system: True

jenkins-agent-workspace:
  file.directory:
    - name: {{ home }}/workspace
    - user: {{ agent.get('user', 'jenkins') }}
    - mode: '0750'
    - makedirs: True
    - require:
      - user: jenkins-agent-user

jenkins-agent-env:
  file.managed:
    - name: /etc/default/jenkins-agent
    - source: salt://jenkins_agent/files/agent.env.jinja
    - template: jinja
    - mode: '0640'
    - context:
        controller: {{ agent.get('controller', 'http://jenkins.example.invalid:8080') }}
        labels: {{ agent.get('labels', 'linux silicon-val') }}
        executors: {{ agent.get('executors', grains.get('num_cpus', 2)) }}

jenkins-agent-service:
  service.running:
    - name: jenkins-agent
    - enable: True
    - watch:
      - file: jenkins-agent-env
    - require:
      - pkg: jenkins-agent-packages
