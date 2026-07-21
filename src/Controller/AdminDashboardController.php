<?php

namespace App\Controller;

use Doctrine\DBAL\Connection;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class AdminDashboardController extends AbstractController
{
    #[Route('/admin', name: 'app_admin_dashboard')]
    public function index(Connection $connection): Response
    {
        $totalClients = (int) $connection->fetchOne('SELECT COUNT(*) FROM client');

        $dernierMois = $connection->fetchOne('SELECT MAX(mois) FROM consommation');

        $revenuMensuel = (float) $connection->fetchOne(
            'SELECT COALESCE(SUM(montant_facture), 0) FROM consommation WHERE mois = ?',
            [$dernierMois]
        );

        $consoMoyenneMo = (float) $connection->fetchOne(
            'SELECT COALESCE(AVG(data_mo), 0) FROM consommation WHERE mois = ?',
            [$dernierMois]
        );

        $facturesImpayees = (int) $connection->fetchOne(
            'SELECT COUNT(*) FROM consommation WHERE mois = ? AND facture_payee = 0',
            [$dernierMois]
        );

        $clientsRisqueEleve = (int) $connection->fetchOne(
            "SELECT COUNT(*) FROM resultats_ml WHERE niveau_risque = 'eleve'"
        );

        $inscriptionsParMois = $connection->fetchAllAssociative(
            "SELECT DATE_FORMAT(date_inscription, '%Y-%m') as mois, COUNT(*) as nb_nouveaux
             FROM client
             GROUP BY mois
             ORDER BY mois ASC"
        );

        $labelsMois = [];
        $dataClients = [];
        $cumul = 0;
        foreach ($inscriptionsParMois as $row) {
            $cumul += (int) $row['nb_nouveaux'];
            $labelsMois[] = $row['mois'];
            $dataClients[] = $cumul;
        }

        return $this->render('admin_dashboard/dashboard.html.twig', [
            'totalClients' => $totalClients,
            'revenuMensuel' => $revenuMensuel,
            'consoMoyenneGo' => round($consoMoyenneMo / 1000, 1),
            'facturesImpayees' => $facturesImpayees,
            'clientsRisqueEleve' => $clientsRisqueEleve,
            'dernierMois' => $dernierMois,
            'labelsMois' => $labelsMois,
            'dataClients' => $dataClients,
        ]);
    }
}