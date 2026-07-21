<?php

namespace App\Controller;

use Doctrine\DBAL\Connection;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class ChurnListController extends AbstractController
{
    #[Route('/admin/churn', name: 'app_admin_churn')]
    public function index(Request $request, Connection $connection): Response
    {
        $niveau = (string) $request->query->get('niveau', '');

        $whereSql = '';
        $params = [];
        if (in_array($niveau, ['eleve', 'moyen', 'faible'], true)) {
            $whereSql = 'WHERE r.niveau_risque = :niveau';
            $params['niveau'] = $niveau;
        }

        $clients = $connection->fetchAllAssociative(
            "SELECT c.id, c.nom, c.prenom, c.gouvernorat, r.probabilite_churn, r.niveau_risque
             FROM resultats_ml r
             INNER JOIN client c ON c.id = r.client_id
             $whereSql
             ORDER BY r.probabilite_churn DESC
             LIMIT 200",
            $params
        );

        $repartition = $connection->fetchAllAssociative(
            'SELECT niveau_risque, COUNT(*) as nb FROM resultats_ml GROUP BY niveau_risque'
        );

        $compteurs = ['eleve' => 0, 'moyen' => 0, 'faible' => 0];
        foreach ($repartition as $r) {
            $compteurs[$r['niveau_risque']] = (int) $r['nb'];
        }

        return $this->render('admin_dashboard/churn.html.twig', [
            'clients' => $clients,
            'niveau' => $niveau,
            'compteurs' => $compteurs,
        ]);
    }
}