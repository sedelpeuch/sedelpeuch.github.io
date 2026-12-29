---
title: "Kubernetes : montée de version avec kubeadm"
description: "Rattraper six versions mineures sur un cluster kubeadm à control-plane unique : ce que l'écart de versions autorise entre l'API server et les kubelets, et ce que kubeadm ne supporte pas."
tags: [orchestration, devops]
series: kubernetes
---

Kubernetes publie environ trois versions mineures par an et ne maintient que les trois dernières. Un cluster installé en 1.29 et laissé tel quel se retrouve deux ans plus tard six mineures derrière la 1.35, sans correctifs de sécurité. kubeadm ne monte le plan de contrôle que d'une mineure à la fois : appliquée à la lettre sur tous les nœuds, la procédure officielle demande six passages complets, donc six évacuations de chaque worker. Réinstaller le cluster évite ces paliers, mais oblige à migrer les données et les accès. Entre les deux, la politique d'écart de versions de Kubernetes laisse les kubelets prendre du retard sur l'API server, et ce retard ramène les évacuations de six à deux par worker, à condition d'accepter un raccourci que kubeadm ne supporte pas officiellement.

<!--truncate-->

## Ce que l'écart de versions autorise

Un cluster en cours de montée fait cohabiter plusieurs versions. La [politique d'écart de versions](https://kubernetes.io/releases/version-skew-policy/) fixe les combinaisons supportées :

| Composant | Écart supporté avec l'API server |
| --- | --- |
| API server | Aucune mineure sautée pendant une montée, même avec une seule instance |
| controller-manager, scheduler | Même mineure, ou une de moins pendant la montée |
| kubelet, kube-proxy | Jusqu'à trois mineures de moins, jamais plus récent |
| kubectl | Une mineure de plus ou de moins |

La limite de trois mineures pour le kubelet date de la 1.25 ; elle était de deux auparavant. Un kubelet 1.29 peut donc rester en service pendant que l'API server passe en 1.30, 1.31, puis 1.32. Le palier suivant le mettrait hors politique : les workers doivent monter avant que l'API server ne passe en 1.33.

Six mineures se découpent alors en deux tranches de trois. Le plan de contrôle franchit chaque palier, les workers seulement deux :

```text
API server  1.29 → 1.30 → 1.31 → 1.32 ─────────→ 1.33 → 1.34 → 1.35
workers     1.29 ───────────────────→ 1.32 ───────────────────→ 1.35
CNI                              mise à jour en 1.32
```

Le drain est la partie coûteuse d'une montée, parce qu'il déplace les applications et oblige le stockage à se resynchroniser. Chaque worker est évacué deux fois au lieu de six. Le nœud de plan de contrôle, lui, suit chaque palier avec son propre kubelet et se vide donc six fois, ce qui pèse peu s'il ne porte ni application ni volume. kube-proxy est mis à jour sur tous les nœuds en même temps que le plan de contrôle : il devient plus récent que le kubelet des workers, un écart permis lui aussi jusqu'à trois mineures.

## Le saut de mineures n'est pas supporté par kubeadm

La politique d'écart porte sur les composants qui tournent ensemble. Elle ne dit rien de l'outil qui les met à jour, et kubeadm a ses propres règles.

Sur un worker, `kubeadm upgrade node` se contente de lire la configuration du cluster et de mettre à jour celle du kubelet local. Le paquet `kubelet` se met à jour ensuite, par le gestionnaire de paquets. Lancée avec un kubeadm 1.32 sur un nœud géré jusque-là par un kubeadm 1.29, la commande aboutit, et le nœud revient `Ready` en 1.32. Le second saut, de 1.32 à 1.35, passe de la même façon.

La documentation exclut pourtant ce raccourci. La page de [montée de version](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/) indique que sauter des mineures n'est pas supporté, et celle sur l'[écart de versions de kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/#version-skew-policy) précise la règle pour un nœud : le kubeadm qui le met à jour doit être de la même mineure que celui qui le gérait, ou d'une mineure de plus. Un saut de trois mineures sort de ce cadre, même quand l'écart entre kubelet et API server reste conforme. Qu'il ait fonctionné sur un cluster ne garantit rien pour un autre, ni pour d'autres versions.

Les mêmes règles laissent une voie plus prudente, déduite de la documentation et non éprouvée ici. `kubeadm upgrade node` ne demande pas d'évacuer le nœud, et kubeadm accepte un kubelet plus ancien que lui de trois mineures au plus. Il est donc possible de faire suivre à kubeadm chaque palier du plan de contrôle sur les workers, sans toucher au paquet `kubelet`, puis de monter le kubelet en une fois. Le nombre de drains reste le même et chaque passage de kubeadm ne franchit qu'une mineure. Le coût se limite à une intervention de plus par palier et par worker.

Dans les deux cas, un premier worker sans donnée critique sert de test. S'il ne revient pas, le retirer du cluster et le joindre à nouveau coûte moins cher qu'une réparation.

## Les paliers du plan de contrôle

Aucun palier ne se défait proprement une fois franchi. Un instantané d'etcd et une copie de `/etc/kubernetes/pki`, rangés hors du nœud, sont donc à prendre avant le premier.

`kubeadm upgrade apply` vérifie que les nœuds sont prêts et que l'écart de versions est respecté, remplace les manifestes des pods statiques (API server, controller-manager, scheduler, etcd), puis met à jour CoreDNS et kube-proxy. Si un composant ne démarre pas, kubeadm remet les manifestes précédents.

Avec un seul nœud de plan de contrôle, rien ne prend le relais pendant qu'un pod statique redémarre. L'API disparaît une première fois pendant `apply`, puis une seconde au redémarrage du kubelet, pour une vingtaine de secondes dans le cas observé. Les applications des workers continuent de répondre, mais rien n'est replanifié et les contrôleurs qui dépendent de l'API perdent leur connexion. Le nœud peut encore s'afficher `Ready` juste après le redémarrage du kubelet, alors que l'API n'est pas encore tombée : un contrôle automatique doit laisser passer cette coupure, puis interroger `/readyz`, avant de conclure.

Chaque palier vise le dernier correctif de sa mineure. Les paquets de `pkgs.k8s.io` sont publiés dans un dépôt distinct par mineure, si bien que la source apt change à chaque palier. Les paquets `kubeadm`, `kubelet` et `kubectl` restent figés (`apt-mark hold`) le reste du temps, sans quoi une mise à jour ordinaire du système pourrait les faire bouger.

Les [certificats gérés par kubeadm](./2025-06-06-renouveler-certificats.md) sont renouvelés au passage. Le fichier `admin.conf` est lui aussi régénéré, mais ses copies distribuées (poste d'administration, secret de CI) gardent leur ancienne échéance et sont à remplacer à la fin.

## CoreDNS et kube-proxy : les réglages faits à la main

kubeadm réécrit à chaque montée des objets que l'administrateur a pu modifier directement dans le cluster. Pour CoreDNS, le sort du `Corefile` dépend de son contenu. Un fichier resté par défaut est remplacé par le nouveau défaut. Un fichier modifié est conservé si aucune option n'est devenue obsolète ; sinon kubeadm tente de le migrer et garde l'original sous la clé `Corefile-backup`.

La migration ne connaît qu'une liste de plugins et d'options. Une option récente du plugin `cache`, comme `disable`, suffit à arrêter la montée sur l'erreur `CoreDNSUnsupportedPlugins`, même quand la version de CoreDNS installée la prend en charge. L'erreur s'ignore avec `--ignore-preflight-errors=CoreDNSUnsupportedPlugins`, à condition de vérifier le résultat : si une migration était nécessaire et qu'elle échoue, kubeadm laisse en place l'ancien `Corefile` et aussi l'ancien Deployment, donc l'ancienne version de CoreDNS.

La configuration de kube-proxy, dans la ConfigMap `kube-proxy`, est elle aussi réécrite. Une adresse d'écoute des métriques ouverte à la supervision, par exemple, est le genre de réglage dont la perte passe inaperçue jusqu'à la prochaine consultation d'un tableau de bord.

Une copie des deux ConfigMaps avant `apply`, comparée à l'état obtenu après, détecte ces pertes à chaque palier. La comparaison porte sur le `Corefile` entier, mais seulement sur les champs modifiés à la main pour kube-proxy : kubeadm y ajoute des champs par défaut d'une mineure à l'autre, et une comparaison stricte signalerait une différence à chaque fois. En cas d'écart, la montée s'arrête avant le drain du nœud.

## Un nœud à la fois, au rythme du stockage

Chaque nœud suit le même cycle, et le premier échec arrête tout :

1. vérifier que tous les nœuds sont `Ready` et que les volumes sont sains ;
2. installer le nouveau kubeadm et mettre à jour la configuration du nœud ;
3. évacuer le nœud, puis installer le nouveau kubelet et le redémarrer ;
4. attendre que le nœud soit `Ready` à la version visée, puis le remettre en service ;
5. attendre que le stockage répliqué soit reconstruit avant de passer au suivant.

Le drain n'est pas facultatif : la politique d'écart exclut une montée de mineure du kubelet avec des pods en place. Un [PodDisruptionBudget](./2026-04-03-kubernetes-haute-disponibilite-pdb.md) trop strict peut le bloquer, d'où un délai maximal (`--timeout`).

L'attente du stockage fixe la durée de l'opération. [Longhorn](./2026-09-27-kubernetes-longhorn.md) patiente dix minutes par défaut avant de recréer une copie absente, et la reconstruction de quelques dizaines de gigaoctets a pris de dix à vingt minutes dans le cas observé. Évacuer trop tôt un nœud qui porte la seule copie saine d'un volume dégradé couperait ce volume ou bloquerait le drain.

L'état `healthy` ne suffit pas à écarter ce cas, et le contrôle porte sur quatre points :

- les pods `longhorn-manager` sont prêts, car ce sont eux qui publient l'état des volumes : redémarrés par une coupure de l'API, ils peuvent laisser affiché un état périmé ;
- les volumes attachés sont sains ;
- aucune reconstruction n'est en cours, un volume pouvant être déclaré sain alors qu'une copie supplémentaire se reconstruit encore ;
- aucun pod n'attend de démarrer, car un volume détaché par le drain sort de la liste des volumes attachés tant que son pod n'a pas redémarré ailleurs.

Les redémarrages automatiques sont suspendus pendant toute la montée. Avec [Kured](./2026-11-18-kubernetes-kured.md), un verrou posé à la main évite qu'un second nœud ne parte pendant que le premier est vide.

Scriptée, la séquence saute les nœuds déjà à la version visée : après une panne corrigée, la même commande reprend là où elle s'était arrêtée.

## Le réseau et le moteur de conteneurs

kubeadm ne met à jour ni le plugin réseau ni le moteur de conteneurs, qui ont chacun leur calendrier.

Le plugin réseau doit supporter la version de l'API à chaque palier. Calico 3.29 est testé de la 1.29 à la 1.32, Calico 3.31 de la 1.32 à la 1.35. La 1.32 est la seule version commune, ce qui place la mise à jour de Calico au milieu du parcours, quand le plan de contrôle y arrive et avant qu'il ne la dépasse. Un tel point de passage se cherche avant de commencer : si les deux plages ne se recouvraient pas, il faudrait une version intermédiaire.

L'[annonce de la 1.35](https://kubernetes.io/blog/2025/12/17/kubernetes-v1-35-release/#final-call-for-containerd-v1-x) la désigne comme la dernière version de Kubernetes à supporter containerd 1.x, mais le blocage technique attendu en 1.36 a depuis été repoussé. containerd 1.x ne sait pas indiquer au kubelet son pilote de cgroups, et le kubelet garde un mécanisme de repli dont le retrait est désormais prévu pour la 1.38, d'après les [notes de version de la 1.37](https://github.com/kubernetes/kubernetes/blob/master/CHANGELOG/CHANGELOG-1.37.md). La branche 1.7 n'est toutefois plus maintenue depuis le 30 septembre 2026, et [containerd](https://github.com/containerd/containerd/blob/main/RELEASES.md#kubernetes-support) recommande la 2.3 ou plus récent pour Kubernetes 1.35.

Le passage à containerd 2.x demande de réécrire `/etc/containerd/config.toml`, dont les sections ont changé de nom. Une configuration régénérée par défaut perd le pilote de cgroups `systemd` et le [runtime NVIDIA](./2026-10-09-kubernetes-gpu-nvidia.md) des nœuds GPU ; les deux sont à remettre avant de redémarrer le nœud. Le changement exige un nœud vide. Mené à part, il ajoute un drain, qu'il est possible d'économiser en le groupant avec une montée du kubelet, mais une panne a alors deux causes possibles.

## Pièges et limites

Il n'y a pas de retour prévu à la mineure précédente. kubeadm restaure les manifestes quand `apply` échoue ; une fois le palier franchi, sa documentation ne décrit aucune redescente, et etcd passe lui-même de la 3.5 à la 3.6 avec Kubernetes 1.34. Le seul recours est une restauration complète depuis la sauvegarde prise au départ. Elle perd tout ce qui a changé dans le cluster depuis la sauvegarde.

Chaque application redémarre au moins une fois par passage sur les workers. Celles qui n'ont qu'un réplica sont coupées le temps de repartir ailleurs, et un pod lié à son nœud par un volume local reste arrêté pendant toute l'intervention.

L'option `--pod-infra-container-image`, supprimée du kubelet en 1.35, l'empêche de démarrer si elle reste dans ses arguments. kubeadm tente de la retirer de `/var/lib/kubelet/kubeadm-flags.env` pendant cette montée, mais pas des endroits où elle aurait été ajoutée à la main. La 1.35 refuse aussi par défaut de démarrer sur un nœud en cgroups v1. Les notes de version de chaque mineure traversée se lisent avant le premier palier, y compris celles où les workers ne s'arrêtent pas.

Un cluster peut rester plusieurs jours entre deux paliers, mais des workers à trois mineures de retard bloquent la montée suivante du plan de contrôle. Si la mineure en place n'est plus maintenue, un correctif de sécurité urgent doit alors attendre que tous les workers soient passés.

## Alternatives

Monter tous les nœuds à chaque mineure est la seule procédure entièrement décrite par la documentation. Elle convient à un cluster sans stockage répliqué ou à une ou deux mineures de retard ; à six mineures, elle triple le nombre de drains et de reconstructions de volumes.

Construire un second cluster à la version cible et y déplacer les applications supprime les paliers et garde un retour possible, puisque l'ancien reste en service. Il faut pour cela des machines en double et une migration des données, ce que des serveurs physiques déjà occupés permettent rarement.

Plusieurs nœuds de plan de contrôle derrière un répartiteur de charge suppriment la coupure de l'API, sans changer le nombre de paliers. Le passage d'un seul nœud à trois est un chantier distinct, à mener avant ou après la montée.

## Conclusion

Regrouper les montées des workers se justifie quand le retard atteint plusieurs mineures et que chaque drain coûte cher, typiquement avec un stockage répliqué sur des disques lents. Le saut direct avec kubeadm reste hors support, et la voie qui fait suivre kubeadm palier par palier mérite d'être essayée d'abord. Un cluster mis à jour au moins une fois par an n'a que trois mineures à rattraper : les workers n'ont alors besoin que d'un seul passage.

## Ressources utiles

- [Montée de version d'un cluster kubeadm](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/)
- [Politique d'écart de versions de Kubernetes](https://kubernetes.io/releases/version-skew-policy/)
- [Écart de versions propre à kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/#version-skew-policy)
- [Versions de Kubernetes testées avec Calico 3.31](https://docs.tigera.io/calico/3.31/getting-started/kubernetes/requirements)
- [Moteurs de conteneurs et pilote de cgroups](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)

## Application / Projet lié

<ProjectLinks>
  <ProjectLink to="/docs/projects/professionnel/sonu-k8s-cluster" title="Cluster Kubernetes interne">Montée de la 1.29 à la 1.35 en décembre 2026 : plan de contrôle palier par palier, workers en deux passages, Calico mis à jour en 1.32, containerd passé en 2.x, attente du stockage répliqué entre deux nœuds.</ProjectLink>
</ProjectLinks>
