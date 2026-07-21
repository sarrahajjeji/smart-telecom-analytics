<?php

namespace App\Controller;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\ParameterType;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class ConsommationListController extends AbstractController
{
    #[Route('/admin/consommations', name: 'app_admin_consommations')]
    public function index(Request $request, Connection $connection): Response
    {
        $mois = (string) $request->query->get('mois', '');
        $statut = (string) $request->query->get('statut', '');
        $q = trim((string) $request->query->get('q', ''));
        $page = max(1, (int) $request->query->get('page', 1));
        $parPage = 25;
        $offset = ($page - 1) * $parPage;

        $conditions = [];
        $params = [];

        if ($mois !== '') {
            $conditions[] = 'co.mois = :mois';
            $params['mois'] = $mois;
        }

        if ($statut === 'payee') {
            $conditions[] = 'co.facture_payee = 1';
        } elseif ($statut === 'impayee') {
            $conditions[] = 'co.facture_payee = 0';
        }

        if ($q !== '') {
            $conditions[] = "(c.nom LIKE :q1 OR c.prenom LIKE :q2 OR CONCAT(c.prenom, ' ', c.nom) LIKE :q3 OR CONCAT(c.nom, ' ', c.prenom) LIKE :q4)";
            $params['q1'] = '%' . $q . '%';
            $params['q2'] = '%' . $q . '%';
            $params['q3'] = '%' . $q . '%';
            $params['q4'] = '%' . $q . '%';
        }

        $whereSql = count($conditions) > 0 ? 'WHERE ' . implode(' AND ', $conditions) : '';

        $totalResultats = (int) $connection->fetchOne(
            "SELECT COUNT(*) FROM consommation co INNER JOIN client c ON c.id = co.client_id $whereSql",
            $params
        );

        $sql = "SELECT co.id, co.mois, co.data_mo, co.minutes_appel, co.sms_count, co.montant_facture, co.facture_payee,
                       c.id as client_id, c.nom, c.prenom
                FROM consommation co
                INNER JOIN client c ON c.id = co.client_id
                $whereSql
                ORDER BY co.mois DESC, co.id DESC
                LIMIT :limit OFFSET :offset";

        $stmt = $connection->prepare($sql);
        foreach ($params as $key => $value) {
            $stmt->bindValue($key, $value);
        }
        $stmt->bindValue('limit', $parPage, ParameterType::INTEGER);
        $stmt->bindValue('offset', $offset, ParameterType::INTEGER);
        $consommations = $stmt->executeQuery()->fetchAllAssociative();

        $nbPages = (int) ceil($totalResultats / $parPage);

        $moisDisponibles = $connection->fetchFirstColumn(
            'SELECT DISTINCT mois FROM consommation ORDER BY mois DESC'
        );

        // Stats rapides pour le mois filtré (ou global si aucun mois choisi)
        $statsWhereSql = $mois !== '' ? 'WHERE mois = :mois' : '';
        $statsParams = $mois !== '' ? ['mois' => $mois] : [];

        $totalFacture = (float) $connection->fetchOne(
            "SELECT COALESCE(SUM(montant_facture), 0) FROM consommation $statsWhereSql",
            $statsParams
        );
        $nbImpayees = (int) $connection->fetchOne(
            "SELECT COUNT(*) FROM consommation " . ($mois !== '' ? 'WHERE mois = :mois AND' : 'WHERE') . " facture_payee = 0",
            $statsParams
        );

        return $this->render('admin_dashboard/consommations.html.twig', [
            'consommations' => $consommations,
            'totalResultats' => $totalResultats,
            'page' => $page,
            'nbPages' => $nbPages,
            'mois' => $mois,
            'statut' => $statut,
            'q' => $q,
            'moisDisponibles' => $moisDisponibles,
            'totalFacture' => $totalFacture,
            'nbImpayees' => $nbImpayees,
        ]);
    }

    #[Route('/admin/consommations/{id}/marquer-payee', name: 'app_admin_consommation_payer', methods: ['POST'], requirements: ['id' => '\d+'])]
    public function marquerPayee(int $id, Request $request, Connection $connection): Response
    {
        if ($this->isCsrfTokenValid('payer-consommation-' . $id, $request->request->get('_token'))) {
            $connection->executeStatement(
                'UPDATE consommation SET facture_payee = 1 WHERE id = ?',
                [$id]
            );
            $this->addFlash('success', 'Facture marquée comme payée.');
        }

        return $this->redirect($request->headers->get('referer') ?: $this->generateUrl('app_admin_consommations'));
    }
}